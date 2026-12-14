#!/usr/bin/env python3
"""Build SUPREM-IV (native 64-bit) in a fresh directory, without installation.

The default is the full production configuration: geometry core (rebuilt from suprem4/core
first), AMD ordering, UMFPACK finite-element solver and the Clipper2 deposition backend, using
all CPU cores.  The build lands in build/native64_<YYYYMMDD>_<commit>[-dirty][_<variant>] and,
for the default configuration, build/latest is pointed at it; tools/launch_suprem4.sh (the
workbench and suprem4/bin/suprem4) runs build/latest.

    python3 tools/build_native64.py              # production build -> build/latest
    python3 tools/build_native64.py --legacy     # the pre-core configuration (no core, legacy solvers)
"""
import argparse
import ctypes.util
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-root", type=Path, default=root / "build")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--cc", default="gcc")
    parser.add_argument("--domain-offset", action=argparse.BooleanOptionalAction, default=True,
                        help="link the Clipper2 deposition domain backend (default on)")
    parser.add_argument("--sanitize", action="store_true",
                        help="build with AddressSanitizer and UndefinedBehaviorSanitizer")
    parser.add_argument("--ordering", choices=["legacy", "amd"], default="amd",
                        help="AMD requires SuiteSparse AMD development headers and library")
    parser.add_argument("--fe-solver", choices=["legacy", "umfpack"], default="umfpack",
                        help="scaled pivoted finite-element LU; requires SuiteSparse UMFPACK")
    parser.add_argument("--geometry-core", type=Path, default=root / "build/core_release",
                        help="CMake build directory of suprem4/core, configured (Release) and rebuilt "
                             "before linking; a build linked with the core always uses it")
    parser.add_argument("--no-geometry-core", dest="geometry_core", action="store_const", const=None,
                        help="build without the geometry core")
    parser.add_argument("--no-core-rebuild", action="store_true",
                        help="link the --geometry-core directory as it is (do not rebuild it)")
    parser.add_argument("--legacy", action="store_true",
                        help="the pre-core configuration: no core, legacy ordering and solver, no domain backend")
    parser.add_argument("--no-latest", action="store_true", help="do not point build/latest at this build")
    args = parser.parse_args()
    if args.legacy:
        args.geometry_core, args.ordering, args.fe_solver, args.domain_offset = None, "legacy", "legacy", False
    production = (args.geometry_core is not None and args.ordering == "amd" and args.fe_solver == "umfpack"
                  and args.domain_offset and not args.sanitize)
    args.build_root.mkdir(parents=True, exist_ok=True)
    if args.geometry_core is not None and not args.no_core_rebuild:
        if not build_core(root, args.geometry_core.resolve(), args.jobs):
            return 1
    work = build_dir(root, args.build_root.resolve(), args, production)
    print(f"Build directory: {work}", flush=True)
    flags = ("-m64 -g -O2 -fopenmp -fcommon -std=gnu89 -Werror=pointer-to-int-cast "
             "-Werror=int-to-pointer-cast -Werror=int-conversion "
             "-Werror=incompatible-pointer-types")
    if args.ordering == "amd":
        flags += " -DSUPREM_USE_AMD"
    if args.fe_solver == "umfpack":
        flags += " -DSUPREM_FE_UMFPACK"
    if args.domain_offset:
        flags += " -DSUPREM_DOMAIN_OFFSET"
    if args.sanitize:
        flags += " -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie -no-pie"
    # A fresh snapshot prevents linking objects built for another architecture
    # or with different flags. Original source-tree objects remain untouched.
    def ignore(directory, names):
        return [name for name in names
                if name.endswith((".o", ".a", ".str"))
                or name.startswith("core")
                or (Path(directory, name).is_file() and name in ("suprem4", "keyread"))]

    shutil.copytree(root / "src", work / "src", ignore=ignore)
    # Generated Makefiles can retain dependencies on 32-bit system headers.
    shutil.copy2(root / "src/Makefile.proto", work / "src/Makefile")
    shutil.copytree(root / "data", work / "data")
    # data/suprem.uk is the compiled form of src/data/suprem.key.  A parameter added to the key
    # file but not compiled is rejected at run time only ("errors detected on command input").
    keyread = root / "src/keyread/keyread"
    if keyread.is_file():
        fresh = work / "suprem.uk.check"
        with (root / "src/data/suprem.key").open() as source:
            subprocess.run([str(keyread), str(fresh)], stdin=source, check=True, stdout=subprocess.DEVNULL)
        if fresh.read_bytes() != (root / "data/suprem.uk").read_bytes():
            sys.exit("data/suprem.uk is older than src/data/suprem.key. Regenerate both copies:\n"
                     "  cd suprem4/src && keyread/keyread data/suprem.uk < data/suprem.key"
                     " && cp data/suprem.uk ../data/suprem.uk")
        fresh.unlink()
    command = ["make", "-j" + str(max(1, args.jobs)), "suprem4",
               "CC=" + args.cc, "COPT=" + flags]
    libraries = ["-lamd"] if args.ordering == "amd" else []
    if args.fe_solver == "umfpack":
        libraries += ["-lumfpack"]
        if ctypes.util.find_library("openblas"):
            libraries += ["-lopenblas"]
    libraries += ["-lgomp"]
    offset_commands = []
    if args.domain_offset:
        vendor = work / 'src/third_party/clipper2'
        sources = [work / 'src/refine/domain_offset.cpp', work / 'src/refine/oxide_repair.cpp', *sorted((vendor / 'src').glob('*.cpp'))]
        cxxflags = ['-std=c++17', '-g', '-O1', '-I', str(vendor / 'include')]
        if args.sanitize:
            cxxflags += ['-fsanitize=address,undefined', '-fno-omit-frame-pointer', '-fno-pie']
        for source in sources:
            offset_commands.append(['c++', *cxxflags, '-c', str(source), '-o', str(source.with_suffix('.o'))])
        archive = work / 'src/libdomain_offset.a'
        offset_commands.append(['ar', 'rcs', str(archive), *map(lambda p:str(p.with_suffix('.o')), sources)])
        libraries += [str(archive), '-lstdc++']
    if args.geometry_core:
        core = args.geometry_core.resolve()
        # The core (with Mmg) is pre-linked into one object that exports only
        # its C API.  It carries its own Clipper2 / CDT predicates, compiled
        # with other flags than SUPREM's domain-offset copy; linked as plain
        # archives, the linker resolved SUPREM's deposition to the core's copy
        # and a build with the core switched off was no longer bit-identical
        # to one without it (WP7).
        api = ['suprem_core_oxidation_check', 'suprem_core_geometry_check', 'suprem_core_set_param', 'suprem_core_regrid', 'suprem_core_regrid_set_material_aware', 'suprem_core_etch', 'suprem_core_deposit', 'suprem_core_isotropic_etch', 'suprem_core_silicide_init', 'suprem_core_silicide', 'suprem_core_device_mesh']
        combined, exported = work / 'src/suprem_core_all.o', work / 'src/suprem_core_api.o'
        offset_commands.append(['ld', '-r', '--force-group-allocation', '-o', str(combined), '--whole-archive',
                                str(core / 'libsuprem_core.a'), str(core / 'third_party/mmg/lib/libmmg2d.a'),
                                '--no-whole-archive'])
        offset_commands.append(['objcopy', *[f'--keep-global-symbol={s}' for s in api],
                                str(combined), str(exported)])
        libraries = [str(exported), *libraries]
        if '-lstdc++' not in libraries:
            libraries.append('-lstdc++')
    command.append('LIBS=' + ' '.join([*libraries, '-lm']))
    manifest = {"command": command, "source_root": str(root), "git": git_state(root),
                "options": {"geometry_core": str(args.geometry_core) if args.geometry_core else None,
                            "ordering": args.ordering, "fe_solver": args.fe_solver,
                            "domain_offset": args.domain_offset, "sanitize": args.sanitize},
                "offset_commands": offset_commands,
                "source_sha256": {str(p.relative_to(work / "src")):
                                  hashlib.sha256(p.read_bytes()).hexdigest()
                                  for p in (work / "src").rglob("*")
                                  if p.is_file() and (p.suffix in (".c", ".h", ".hpp", ".cpp", ".f", ".proto")
                                                     or p.name in ("Makefile", "LICENSE"))},
                "data_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in (work / "data").iterdir() if p.is_file()}}
    (work / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")
    log = work / "build.log"
    with log.open("w") as output:
        for offset_command in offset_commands:
            result = subprocess.run(offset_command, cwd=work / 'src', stdout=output, stderr=subprocess.STDOUT)
            if result.returncode:
                print(f'Domain backend build failed: {log}')
                return 1
        result = subprocess.run(command, cwd=work / "src", stdout=output,
                                stderr=subprocess.STDOUT)
    if result.returncode:
        print(f"Build failed; diagnostics: {log}")
        print("\n".join(log.read_text().splitlines()[-35:]))
        return 1
    binary = work / "src/suprem4"
    ident = binary.read_bytes()[:5]
    if ident != b"\x7fELF\x02":
        print(f"Expected a 64-bit ELF executable: {binary}")
        return 1
    print(f"Native 64-bit candidate: {binary}\nBuild log: {log}")
    if production and not args.no_latest:
        link = args.build_root.resolve() / "latest"
        tmp = link.with_name(".latest.tmp")
        tmp.unlink(missing_ok=True)
        tmp.symlink_to(work.name)
        tmp.replace(link)
        print(f"build/latest -> {work.name}")
    return 0


def git_state(root):
    """(commit, dirty) of the source tree; dirty = uncommitted changes under src/, core/ or data/"""
    def git(*a):
        try:
            r = subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
        except OSError:
            return None
        return r.stdout.strip() if r.returncode == 0 else None
    commit = git("rev-parse", "--short", "HEAD")
    status = git("status", "--porcelain", "--untracked-files=no", "--", "src", "core", "data")
    return {"commit": commit, "dirty": bool(status)}


def build_dir(root, build_root, args, production):
    """build/native64_<YYYYMMDD>_<commit>[-dirty][_<variant>][_<n>]"""
    g = git_state(root)
    name = f"native64_{datetime.date.today():%Y%m%d}_{g['commit'] or 'nogit'}" + ("-dirty" if g["dirty"] else "")
    if not production:
        variant = []
        if args.geometry_core is None: variant.append("nocore")
        if args.ordering != "amd" or args.fe_solver != "umfpack": variant.append("legacysolver")
        if not args.domain_offset: variant.append("nooffset")
        if args.sanitize: variant.append("asan")
        name += "_" + "-".join(variant or ["custom"])
    work, n = build_root / name, 2
    while work.exists():
        work, n = build_root / f"{name}_{n}", n + 1
    work.mkdir()
    return work


def build_core(root, core, jobs):
    """configure (once, Release) and rebuild the geometry core library and Mmg"""
    log = core.parent / f"{core.name}.build.log"
    with log.open("w") as out:
        if not (core / "CMakeCache.txt").exists():
            r = subprocess.run(["cmake", "-S", str(root / "core"), "-B", str(core), "-DCMAKE_BUILD_TYPE=Release"],
                               stdout=out, stderr=subprocess.STDOUT)
            if r.returncode:
                print(f"Geometry core configure failed: {log}")
                return False
        r = subprocess.run(["cmake", "--build", str(core), "-j", str(jobs), "--target", "suprem_core", "libmmg2d_a"],
                           stdout=out, stderr=subprocess.STDOUT)
    if r.returncode:
        print(f"Geometry core build failed: {log}")
        print("\n".join(log.read_text().splitlines()[-30:]))
        return False
    print(f"Geometry core: {core}", flush=True)
    return True


if __name__ == "__main__":
    raise SystemExit(main())
