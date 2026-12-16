"""Genius TET4_FVM dual volumes (process3d audit P0.1, P2.1).

Compiles suprem4/tests/genius/tet4_fvm_check.cc against the objects of the local Genius
build (Genius-TCAD-Open/build/default, made by ``./waf build``) and runs it: truncated node
volumes must stay positive and sum to the tet on obtuse, cap, sliver and needle tets; the
clipped couplings must integrate to the tet volume; a coplanar tet must not crash.
Skipped when Genius has not been built.
"""
import ast
import glob
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GEN = os.path.join(ROOT, "Genius-TCAD-Open")
BUILD = os.path.join(GEN, "build", "default")
SRC = os.path.join(ROOT, "suprem4", "tests", "genius", "tet4_fvm_check.cc")


def _cache():
    env = {}
    with open(os.path.join(BUILD, "c4che", "_cache.py")) as f:
        for line in f:
            if " = " in line:
                k, v = line.split(" = ", 1)
                try:
                    env[k.strip()] = ast.literal_eval(v.strip())
                except (ValueError, SyntaxError):
                    pass
    return env


def _flat(v):
    return [v] if isinstance(v, str) else list(v or [])


@pytest.mark.skipif(not os.path.exists(os.path.join(BUILD, "src", "genius.LINUX"))
                    or shutil.which("g++") is None, reason="Genius build not found")
def test_tet4_fvm_volumes(tmp_path):
    env = _cache()
    inc = [d for d in glob.glob(os.path.join(GEN, "include", "**"), recursive=True)
           if os.path.isdir(d)]
    cflags = ["-std=c++14", "-O1"] + _flat(env.get("CXXFLAGS_PETSC")) + \
        ["-I" + d for d in inc] + ["-I" + BUILD, "-I" + os.path.join(BUILD, "src", "parser")]
    obj = str(tmp_path / "t.o")
    r = subprocess.run(["g++"] + cflags + ["-c", SRC, "-o", obj], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-4000:]
    # the genius objects without main(); the other hook and material objects belong to
    # the plugin shared libraries (each defines get_hook / PMI entry points)
    def _keep(o):
        name = os.path.basename(o)
        if name.startswith("main.cc."):
            return False
        if os.sep + "hook" + os.sep in o:
            return name.startswith("dlhook.cc.")
        if os.sep + "material" + os.sep in o:
            return name.endswith(".cc.2.o")
        return True
    objs = [o for o in glob.glob(os.path.join(BUILD, "src", "**", "*.o"), recursive=True)
            if _keep(o)]
    libs = _flat(env.get("LINKFLAGS_PETSC")) + _flat(env.get("LINKFLAGS_CGNS")) + \
        ["-l" + x for x in _flat(env.get("LIB_CGNS")) + _flat(env.get("LIB_MATH"))] + ["-ldl"]
    libs = [x for x in libs if x]
    exe = str(tmp_path / "tet4check")
    r = subprocess.run(["g++", obj] + objs + libs + ["-o", exe], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-4000:]
    r = subprocess.run([exe], capture_output=True, text=True, timeout=60)
    print(r.stdout)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ALL OK" in r.stdout
