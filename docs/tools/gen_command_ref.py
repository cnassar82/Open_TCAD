#!/usr/bin/env python3
"""Generate the SUPREM-IV command reference (MkDocs Markdown) and online help/ man pages.

Source of truth:
  - suprem4/src/data/suprem.key (cards, parameters, types, defaults, units, comments)
  - Optional hand-written card notes in docs/commands/<card>.md
  - Baseline comparison against initial commit 3c3a68c to tag fork additions as NEW.

Usage:
  python3 docs/tools/gen_command_ref.py            # write docs/reference/commands.md & suprem4/help/*.h
  python3 docs/tools/gen_command_ref.py --check    # verify 100% coverage & up-to-date outputs
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
KEY_PATH = ROOT / "suprem4/src/data/suprem.key"
HELP_DIR = ROOT / "suprem4/help"
NOTES_DIR = ROOT / "docs/commands"
OUT_MD = ROOT / "docs/reference/commands.md"
BASELINE_COMMIT = "3c3a68c"

# Fallback descriptions for cards/parameters whose suprem.key entries had no units or comment.
FALLBACK_CARD_DESC = {
    "echo": "Print a message or evaluated expression to standard output.",
    "man": "Display online help for a SUPREM-IV command from the help directory.",
    "initialize": "Initialize the simulation mesh, wafer orientation, and background doping (or read a structure file).",
    "line": "Define a 1D mesh grid line location and spacing along the X or Y axis.",
    "region": "Define a rectangular material region bounded by tagged mesh lines.",
    "boundary": "Set boundary conditions along exposed or reflective edges of the structure.",
    "eliminate": "Remove mesh lines in specified regions to coarsen the initial rectangular grid.",
    "method": "Configure numerical discretization, solvers, oxidation/diffusion models, and mesh limits.",
    "diffuse": "Perform thermal diffusion, oxidation, or continuous temperature-ramp annealing.",
    "implant": "Perform analytical (Gaussian, Pearson, dual-Pearson, tilted) ion implantation.",
    "deposit": "Deposit a conformal or planar material layer onto the top surface of the structure.",
    "etch": "Remove material isotropically, directionally, by polygon, CMP, or all of a material.",
    "structure": "Write or read a SUPREM-IV structure file (.str) or export mesh/doping data.",
    "select": "Select an expression or doping/solution quantity for plotting, printing, or extraction.",
    "plot.1d": "Plot a 1D cross-section of the selected quantity.",
    "plot.2d": "Plot a 2D mesh, boundary, or contour visualization.",
    "contour": "Draw iso-concentration or iso-value contour lines on a 2D plot.",
    "color": "Fill 2D plot regions by material or contour level.",
    "label": "Place text annotations on the active plot.",
    "print.1d": "Print tabulated 1D cross-section values of the selected quantity.",
    "extract": "Extract scalar process metrics (thickness, junction depth, integrated dose) from the structure.",
    "profile": "Read an external 1D doping profile file into the structure.",
    "option": "Control interactive echoing, verbosity, and runtime diagnostic flags.",
    "mode": "Select 1D or 2D simulation mode.",
    "quit": "Terminate the SUPREM-IV simulation cleanly.",
    "source": "Read and execute commands from an external deck file.",
    "set": "Define a deck macro/variable for text substitution.",
    "unset": "Remove a previously defined deck macro/variable.",
    "define": "Define a named macro.",
    "undef": "Remove a named macro.",
    "foreach": "Iterate a command block over a list of values.",
    "end": "Terminate a foreach block.",
    "cpu": "Report elapsed CPU time.",
    "base.mesh": "Configure base mesh parameters.",
    "poly": "Set polysilicon material and diffusion properties.",
    "silicon": "Set silicon material and physical properties.",
    "oxide": "Set silicon dioxide growth, viscosity, and stress parameters.",
    "nitride": "Set silicon nitride material and mechanical properties.",
    "aluminum": "Set aluminum material properties.",
    "photoresist": "Set photoresist material properties.",
    "oxynitride": "Set oxynitride material properties.",
    "gaas": "Set GaAs material properties.",
    "ambient": "Set ambient gas/interface properties.",
    "material": "Set generic material properties.",
    "boron": "Configure boron diffusivity, clustering, segregation, activation kinetics, and poly limits.",
    "phosphorus": "Configure phosphorus diffusivity, clustering, segregation, activation kinetics, poly limits, and interface trapping.",
    "arsenic": "Configure arsenic diffusivity, clustering, segregation, activation kinetics, and poly limits.",
    "antimony": "Configure antimony diffusivity, clustering, segregation, activation kinetics, and poly limits.",
    "beryllium": "Configure beryllium diffusion and segregation parameters.",
    "magnesium": "Configure magnesium diffusion and segregation parameters.",
    "selenium": "Configure selenium diffusion and segregation parameters.",
    "isilicon": "Configure implanted silicon damage/interstitial parameters.",
    "tin": "Configure tin diffusion parameters.",
    "germanium": "Configure germanium diffusion parameters.",
    "zinc": "Configure zinc diffusion parameters.",
    "carbon": "Configure carbon diffusion parameters.",
    "cesium": "Configure cesium diffusion parameters.",
    "gold": "Configure gold diffusion and trap parameters.",
    "gallium": "Configure gallium diffusion parameters.",
    "interstitial": "Configure silicon self-interstitial diffusion, recombination, and {311} cluster kinetics.",
    "vacancy": "Configure silicon vacancy diffusion, equilibrium concentration, and recombination parameters.",
    "trap": "Configure point-defect trap parameters.",
    "impurity": "Define or modify a custom user impurity species.",
    "regrid": "Adaptively refine or coarsen the mesh using solution gradients or geometry-core remeshing.",
    "remesh": "Rebuild or adapt the 2D mesh through the geometry core.",
    "contact": "Define an electrical contact region for device interface export.",
    "bias": "Apply bias conditions (legacy device module).",
    "solve": "Solve electrical equations (legacy device module).",
    "device": "Configure legacy device-solver options.",
    "v": "Apply voltage bias (legacy device module).",
    "i": "Apply current bias (legacy device module).",
    "q": "Set charge (legacy device module).",
}

# Known semantic descriptions for common short parameter names that lack units in legacy suprem.key.
FALLBACK_PARAM_DESC = {
    "x": "X coordinate (µm).",
    "y": "Y coordinate (µm).",
    "x.min": "Minimum X coordinate (µm).",
    "x.max": "Maximum X coordinate (µm).",
    "y.min": "Minimum Y coordinate (µm).",
    "y.max": "Maximum Y coordinate (µm).",
    "xlo": "Lower X boundary tag or coordinate.",
    "xhi": "Upper X boundary tag or coordinate.",
    "ylo": "Lower Y boundary tag or coordinate.",
    "yhi": "Upper Y boundary tag or coordinate.",
    "loc": "Grid line coordinate (µm).",
    "spac": "Target grid spacing at this line (µm).",
    "tag": "Symbolic label assigned to this mesh line.",
    "name": "Identifier name.",
    "infile": "Input filename.",
    "outfile": "Output filename.",
    "file": "File path.",
    "value": "Parameter value.",
    "clear": "Clear previous plot before drawing.",
    "axis": "Draw coordinate axes.",
    "bound": "Draw material boundaries.",
    "grid": "Draw mesh triangulation.",
    "silicon": "Select silicon material.",
    "oxide": "Select silicon dioxide (SiO2) material.",
    "nitride": "Select silicon nitride (Si3N4) material.",
    "poly": "Select polysilicon material.",
    "polysilicon": "Select polysilicon material.",
    "aluminum": "Select aluminum material.",
    "photoresist": "Select photoresist material.",
    "oxynitride": "Select oxynitride material.",
    "gaas": "Select gallium arsenide material.",
    "gas": "Select gas/ambient region.",
    "all": "Apply operation to the entire region/material.",
    "arsenic": "Select arsenic impurity.",
    "phosphorus": "Select phosphorus impurity.",
    "boron": "Select boron impurity.",
    "antimony": "Select antimony impurity.",
    "gallium": "Select gallium impurity.",
    "gold": "Select gold impurity.",
    "beryllium": "Select beryllium impurity.",
    "magnesium": "Select magnesium impurity.",
    "selenium": "Select selenium impurity.",
    "isilicon": "Select silicon self-implant species.",
    "tin": "Select tin impurity.",
    "germanium": "Select germanium impurity.",
    "zinc": "Select zinc impurity.",
    "carbon": "Select carbon impurity.",
    "cesium": "Select cesium impurity.",
    "bf2": "Select BF2 molecular implant species.",
    "interstitial": "Select silicon self-interstitials.",
    "vacancy": "Select silicon vacancies.",
    "electrons": "Select electron carrier concentration.",
    "holes": "Select hole carrier concentration.",
    "material": "Material selector switch.",
    "impurity": "Impurity selector switch.",
    "ambient": "Furnace ambient gas selector.",
    "orientation": "Wafer crystallographic orientation selector.",
    "model": "Physical or numerical model selector.",
}

DECL_RE = re.compile(
    r"^(card|switch|float|integer|boolean|string)\s+([A-Za-z0-9_.\-/]+)(?:\s*=\s*([^\s;]+))?",
)
QUOTED_ATTR_RE = re.compile(r'\b(units|message)\s*=\s*"([^"]*)"')


@dataclass
class Param:
    name: str
    ptype: str
    default: str = ""
    units: str = ""
    message: str = ""
    comment: str = ""
    parent: str = ""
    is_new: bool = False

    @property
    def description(self) -> str:
        for cand in (self.units, self.comment, self.message):
            text = cand.strip()
            if text and text.lower() not in {"???", "?"}:
                return text
        low = self.name.lower()
        if low in FALLBACK_PARAM_DESC:
            return FALLBACK_PARAM_DESC[low]
        if self.parent:
            return f"{self.ptype.capitalize()} option under `{self.parent}`."
        return f"{self.ptype.capitalize()} parameter `{self.name}`."


@dataclass
class Card:
    name: str
    comment: str = ""
    params: list[Param] = field(default_factory=list)
    is_new: bool = False

    @property
    def description(self) -> str:
        low = self.name.lower()
        if low in FALLBACK_CARD_DESC:
            return FALLBACK_CARD_DESC[low]
        if self.comment.strip():
            return self.comment.strip()
        return f"SUPREM-IV `{self.name}` command."


def parse_keyfile(text: str) -> list[Card]:
    """Parse suprem.key into an ordered list of Card objects with flattened Param lists."""
    cards: list[Card] = []
    current_card: Card | None = None
    group_stack: list[str] = []
    pending_comments: list[str] = []
    stmt_lines: list[str] = []
    last_group_name = ""

    def clean_comment(line: str) -> str:
        s = line.lstrip("#").strip()
        if re.match(r"^card\s+\d+$", s, re.I):
            return ""
        if set(s) <= {"*", "-", "=", "/", " "}:
            return ""
        return s

    def flush_statement(raw: str) -> None:
        nonlocal current_card, last_group_name, pending_comments
        s = raw.strip()
        if not s:
            return
        m = DECL_RE.match(s)
        if not m:
            pending_comments.clear()
            return
        ptype, name, default = m.group(1), m.group(2), (m.group(3) or "").strip()
        attrs = dict(QUOTED_ATTR_RE.findall(s))
        comment = " ".join(c for c in pending_comments if c)
        pending_comments.clear()
        if ptype == "card":
            current_card = Card(name=name, comment=comment)
            cards.append(current_card)
            last_group_name = ""
        elif current_card is not None:
            parent = ".".join(g for g in group_stack if g)
            current_card.params.append(
                Param(
                    name=name,
                    ptype=ptype,
                    default=default,
                    units=attrs.get("units", ""),
                    message=attrs.get("message", ""),
                    comment=comment,
                    parent=parent,
                )
            )
            last_group_name = name

    for raw_line in text.splitlines():
        # Strip inline comment while preserving quoted strings
        in_quote = False
        code_chars = []
        inline_comment = ""
        for idx, ch in enumerate(raw_line):
            if ch == '"':
                in_quote = not in_quote
                code_chars.append(ch)
            elif ch == "#" and not in_quote:
                inline_comment = raw_line[idx + 1 :].strip()
                break
            else:
                code_chars.append(ch)
        code = "".join(code_chars).strip()
        if not code:
            c = clean_comment(inline_comment)
            if c and not stmt_lines:
                pending_comments.append(c)
            continue

        # Process braces and semicolons cleanly
        token = ""
        for ch in code:
            if ch == ";":
                stmt_lines.append(token)
                token = ""
                if inline_comment and not pending_comments:
                    c = clean_comment(inline_comment)
                    if c:
                        pending_comments.append(c)
                flush_statement(" ".join(stmt_lines))
                stmt_lines.clear()
            elif ch == "{":
                if token.strip() or stmt_lines:
                    stmt_lines.append(token)
                    token = ""
                    flush_statement(" ".join(stmt_lines))
                    stmt_lines.clear()
                if last_group_name:
                    group_stack.append(last_group_name)
                else:
                    group_stack.append("")
                last_group_name = ""
            elif ch == "}":
                if token.strip() or stmt_lines:
                    stmt_lines.append(token)
                    token = ""
                    flush_statement(" ".join(stmt_lines))
                    stmt_lines.clear()
                if group_stack:
                    group_stack.pop()
                pending_comments.clear()
            else:
                token += ch
        if token.strip():
            stmt_lines.append(token)

    return cards


def load_baseline_keys() -> tuple[set[str], dict[str, set[str]]]:
    """Return (card_names, {card_name: {param_names}}) from the initial upstream commit."""
    try:
        out = subprocess.check_output(
            ["git", "show", f"{BASELINE_COMMIT}:suprem4/src/data/suprem.key"],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return set(), {}
    base_cards = parse_keyfile(out)
    card_names = {c.name.lower() for c in base_cards}
    param_map = {c.name.lower(): {p.name.lower() for p in c.params} for c in base_cards}
    return card_names, param_map


def tag_new_items(cards: list[Card]) -> None:
    base_cards, base_params = load_baseline_keys()
    if not base_cards:
        return
    for card in cards:
        cname = card.name.lower()
        if cname not in base_cards:
            card.is_new = True
            for p in card.params:
                p.is_new = True
        else:
            known = base_params.get(cname, set())
            for p in card.params:
                if p.name.lower() not in known:
                    p.is_new = True


def load_card_note(card_name: str) -> str:
    note_file = NOTES_DIR / f"{card_name.lower()}.md"
    if note_file.is_file():
        return note_file.read_text(encoding="utf-8").strip()
    return ""


def render_man_page(card: Card) -> str:
    lines = [
        f"NAME",
        f"    {card.name}" + ("  [NEW in Open TCAD]" if card.is_new else ""),
        "",
        "SYNOPSIS",
        f"    {card.description}",
        "",
    ]
    note = load_card_note(card.name)
    if note:
        lines += ["NOTES", "    " + note.replace("\n", "\n    "), ""]
    if card.params:
        lines.append("PARAMETERS")
        for p in card.params:
            tag = " [NEW]" if p.is_new else ""
            default = f" (default={p.default})" if p.default else ""
            group = f" [{p.parent}]" if p.parent else ""
            lines.append(f"    {p.name:<18} {p.ptype:<8}{default}{group}{tag}")
            lines.append(f"        {p.description}")
        lines.append("")
    return "\n".join(lines)


def render_index_man(cards: list[Card]) -> str:
    lines = [
        "OPEN TCAD SUPREM-IV ONLINE HELP",
        "================================",
        "",
        "Type `man <command>` for detailed parameters of any command below.",
        "Commands tagged [NEW] were added in the Open TCAD fork.",
        "",
    ]
    for card in sorted(cards, key=lambda c: c.name.lower()):
        tag = " [NEW]" if card.is_new else ""
        lines.append(f"  {card.name:<16} {card.description}{tag}")
    lines.append("")
    return "\n".join(lines)


def render_markdown(cards: list[Card]) -> str:
    new_cards = sum(1 for c in cards if c.is_new)
    new_params = sum(1 for c in cards for p in c.params if p.is_new)
    lines = [
        "# SUPREM-IV Command Reference",
        "",
        "Auto-generated from `suprem4/src/data/suprem.key` by `docs/tools/gen_command_ref.py`.",
        f"Covers **{len(cards)} commands** ({new_cards} new commands and {new_params} new parameters tagged `NEW` relative to upstream SUPREM-IV.GS).",
        "",
        "> **Tip:** In Open TCAD Workbench, most common commands can be inserted and edited through the process wizards. This reference documents the underlying card syntax for users editing decks directly.",
        "",
        "## Command Index",
        "",
        "| Command | Summary |",
        "|---|---|",
    ]
    for card in sorted(cards, key=lambda c: c.name.lower()):
        badge = " `NEW`" if card.is_new else ""
        anchor = card.name.lower().replace(".", "")
        desc = card.description.replace("|", "\\|")
        lines.append(f"| [`{card.name}`](#{anchor}){badge} | {desc} |")
    lines.append("")

    for card in sorted(cards, key=lambda c: c.name.lower()):
        lines.append(f"## `{card.name}`")
        lines.append("")
        if card.is_new:
            lines.append("`NEW` in Open TCAD.")
            lines.append("")
        lines.append(card.description)
        lines.append("")
        note = load_card_note(card.name)
        if note:
            lines.append(note)
            lines.append("")
        if not card.params:
            lines.append("_No parameters._")
            lines.append("")
            continue
        lines.append("| Parameter | Type | Default | Description |")
        lines.append("|---|---|---|---|")
        for p in card.params:
            pbadge = " `NEW`" if p.is_new else ""
            pname = f"`{p.name}`" + (f" _(in `{p.parent}`)_" if p.parent else "") + pbadge
            default = f"`{p.default}`" if p.default else "—"
            desc = p.description.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {pname} | `{p.ptype}` | {default} | {desc} |")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify coverage and up-to-date outputs without writing")
    args = parser.parse_args()

    cards = parse_keyfile(KEY_PATH.read_text(encoding="utf-8", errors="replace"))
    tag_new_items(cards)

    # Coverage validation: every card and parameter must have a non-empty description
    missing = []
    for card in cards:
        if not card.description.strip():
            missing.append(f"card {card.name}")
        for p in card.params:
            if not p.description.strip():
                missing.append(f"param {card.name}.{p.name}")
    if missing:
        print("ERROR: missing descriptions:", ", ".join(missing[:20]), file=sys.stderr)
        return 1

    md_text = render_markdown(cards)
    help_files = {"suprem.h": render_index_man(cards)}
    for card in cards:
        help_files[f"{card.name.lower()}.h"] = render_man_page(card)

    if args.check:
        stale = []
        if not OUT_MD.is_file() or OUT_MD.read_text(encoding="utf-8") != md_text:
            stale.append(str(OUT_MD.relative_to(ROOT)))
        for fname, content in help_files.items():
            path = HELP_DIR / fname
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                stale.append(str(path.relative_to(ROOT)))
        if stale:
            print("ERROR: generated command reference / help pages are out of date:", file=sys.stderr)
            for s in stale[:20]:
                print(f"  - {s}", file=sys.stderr)
            return 1
        print(f"PASS command reference check: {len(cards)} cards, {sum(len(c.params) for c in cards)} parameters, {len(help_files)} help pages.")
        return 0

    OUT_MD.parent.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text(md_text, encoding="utf-8")
    HELP_DIR.mkdir(parents=True, exist_ok=True)
    for fname, content in help_files.items():
        (HELP_DIR / fname).write_text(content, encoding="utf-8")

    print(
        f"Generated {OUT_MD.relative_to(ROOT)} and {len(help_files)} help pages in {HELP_DIR.relative_to(ROOT)} "
        f"({len(cards)} cards, {sum(len(c.params) for c in cards)} parameters)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
