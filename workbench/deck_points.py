"""Cut a SUPREM4 deck at a statement: run it up to a point, or restart it from a saved structure.

Both cuts are made on the rendered case deck, after the {{factor}} values and the mask cards are
filled in, so a partial run executes exactly the cards a full run would. This matters for mask decks:
the maskgrid mesh lines depend on etches later in the deck, so truncating the editor deck before
rendering would give a different mesh. Before rendering, every statement of the editor deck is
tagged with a marker comment holding its editor lines; the markers survive rendering and are
removed from the deck that runs.

A restart replaces the statements before a checkpoint with `structure infile=`. A structure file
holds the mesh, regions, solution fields, substrate orientation and last temperature, but not
method, option or coefficient cards, so those are replayed in front of the load. A checkpoint is
offered only when every statement before it (ignoring output-only cards) is identical, after
rendering, to the current deck: anything else would restart from a state the deck does not produce.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

MARK = re.compile(r"^#@@wb (\d+) (\d+)\s*$")
RESTART_MARK = "#@@wb restart"
RESTART_FILE = "restart-checkpoint.str"
COMMENT = re.compile(r"""("[^"]*"|'[^']*')|[#!].*$""")
OUTFILE = re.compile(r"""\boutf\w*\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s#]+))""", re.I)
INFILE = re.compile(r"\binf\w*\s*=", re.I)

# The SUPREM4 command table (src/main.c), by what a command does to the simulator state.
STATE = ("option", "method", "vacancy", "interstitial", "antimony", "arsenic", "boron", "oxide",
         "phosphorus", "gold", "material", "cesium", "trap", "mode", "beryllium", "magnesium", "selenium",
         "isilicon", "tin", "germanium", "zinc", "carbon", "generic", "cpulog")
STRUCTURE = ("initialize", "line", "region", "boundary", "structure", "deposit", "etch", "implant",
             "diffuse", "stress", "profile", "device", "remesh", "regrid")
OUTPUT = ("echo", "man", "plot.2d", "select", "contour", "plot.1d", "print.1d", "pause", "printf")
# Shell keywords are matched whole (src/shell/lex.c).
SHELL = ("quit", "exit", "bye", "logout", "end", "source", "for", "foreach", "undef", "define", "set",
         "unset", "cd", "help")
COMMANDS = {**{name: "state" for name in STATE}, **{name: "structure" for name in STRUCTURE},
            **{name: "output" for name in OUTPUT}}


def command_name(word: str) -> str | None:
    """The command a card's first word runs: a shell keyword, or a unique prefix of a command."""
    word = word.casefold()
    if word in SHELL or word in COMMANDS:
        return word
    matches = [name for name in COMMANDS if name.startswith(word)]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class Card:
    first: int      # editor lines of the statement (rendered line numbers when the deck has no markers)
    last: int
    start: int      # index range [start, end) in the unmarked rendered lines
    end: int
    text: str       # comments removed, continuation lines joined
    command: str | None

    @property
    def kind(self) -> str:
        if self.command in SHELL:
            return "shell"
        return COMMANDS.get(self.command, "unknown")

    @property
    def signature(self) -> str:
        return " ".join(self.text.split()).casefold()

    @property
    def output(self) -> str | None:
        """The file a plain `structure outfile=` card writes, if this is one."""
        if self.command != "structure" or INFILE.search(self.text):
            return None
        words = {word.split("=", 1)[0].casefold() for word in self.text.split()[1:]}
        if words & {"count", "flip.y", "scale"}:   # renamed or transformed output: not a checkpoint
            return None
        found = OUTFILE.search(self.text)
        return next(value for value in found.groups() if value) if found else None

    @property
    def compared(self) -> bool:
        """Whether the card changes what a checkpoint holds (output cards and saves do not)."""
        if self.kind == "output" or (self.command == "structure" and not INFILE.search(self.text)):
            return False
        return not (self.command in {"set", "unset"} and self.signature.split()[1:] == ["echo"])


def continues(card: Card) -> bool:
    """Whether a diffuse card has the continue flag (it resumes the previous diffusion)."""
    for word in card.text.split()[1:]:
        key, _, value = word.partition("=")
        if key.casefold().startswith("cont") and value.casefold() not in {"false", "f", "0", "off"}:
            return True
    return False


def unmark(text: str) -> tuple[list[str], list[tuple[int, int]]]:
    """The rendered lines without markers, and the editor lines (first, last) each one comes from."""
    lines, origins, origin = [], [], (0, 0)
    for line in text.splitlines():
        found = MARK.match(line)
        if found:
            origin = int(found[1]), int(found[2])
        elif line.strip() != RESTART_MARK:
            lines.append(line)
            origins.append(origin)
    return lines, origins


def cards(text: str) -> tuple[list[str], list[Card]]:
    """Group a deck into statements. Marked decks report editor lines, others their own lines."""
    lines, origins = unmark(text)
    marked = any(MARK.match(line) for line in text.splitlines())
    result, parts, start = [], [], 0
    for index, line in enumerate(lines):
        visible = COMMENT.sub(lambda match: match[1] or "", line).strip()
        if not visible:
            continue
        if not parts:
            start = index
        parts.append(visible.removesuffix("\\").rstrip())
        if visible.endswith("\\"):
            continue
        card = " ".join(parts)
        parts.clear()
        first, last = (origins[start][0], origins[index][1]) if marked else (start + 1, index + 1)
        result.append(Card(first, last, start, index + 1, card, command_name(card.split()[0])))
    return lines, result


def annotate(deck: str) -> str:
    """Tag each statement of an editor deck with a marker comment holding its line numbers."""
    statements = {card.first: card for card in cards(deck)[1]}
    out = []
    for number, line in enumerate(deck.splitlines(keepends=True), 1):
        if number in statements:
            out.append(f"#@@wb {number} {statements[number].last}\n")
        out.append(line)
    return "".join(out)


def strip(text: str) -> str:
    return "\n".join(unmark(text)[0]) + "\n"


def run_to_line(deck: str, cursor: int) -> int:
    """The last editor line a run to `cursor` executes.

    That is the end of the statement on (or above) the cursor line, extended to a whole etch
    polygon (start ... done) or loop, which cannot be cut in the middle.
    """
    statements = cards(deck)[1]
    index = max((i for i, card in enumerate(statements) if card.first <= cursor), default=None)
    if index is None:
        raise ValueError("Put the cursor on a process step: the run stops after that step.")
    if not any(card.command == "initialize" or (card.command == "structure" and INFILE.search(card.text))
               for card in statements[:index + 1]):
        raise ValueError("Put the cursor on or after the initialize (or structure infile=) card: "
                         "before it there is no structure to save.")
    depth, polygon, j = 0, False, -1
    while j < index or depth or polygon:
        j += 1
        if j == len(statements):
            raise ValueError("The deck ends inside an etch polygon or a loop, so it has no stop point there.")
        card = statements[j]
        words = set(card.signature.split())
        if card.command in {"for", "foreach"}:
            depth += 1
        elif card.command == "end":
            depth = max(0, depth - 1)
        elif card.command == "etch":
            polygon = bool(words & {"start", "continue"}) or (polygon and "done" not in words)
    return statements[j].last


def truncate(rendered: str, stop: int, checkpoint: str) -> str:
    """The marked rendered deck up to editor line `stop`, ending with a save of the structure."""
    out, keep = [], True
    for line in rendered.splitlines():
        found = MARK.match(line)
        if found:
            keep = int(found[1]) <= stop
        elif keep:
            out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join([*out, "", f"# Run to line {stop}: save the structure here.",
                      f"structure outfile={checkpoint}"]) + "\n"


def complete_structure(path: Path) -> bool:
    """Whether a structure file was fully written (a killed run can leave a truncated one)."""
    try:
        with Path(path).open("rb") as stream:
            size = stream.seek(0, 2)
            block = 64 * 1024
            while True:                    # the end of the file decides: structures are read on every status check
                block = min(block, size)
                stream.seek(size - block)
                data = stream.read(block)
                if not data.endswith(b"\n"):
                    return False
                lines = data.splitlines()
                if block < size:
                    lines = lines[1:]      # the first line of the block may be cut
                for line in reversed(lines):
                    if line.startswith(b"G"):      # process-surface records follow the impurity flags
                        continue
                    return line.startswith(b"I ")
                if block == size:
                    return False
                block *= 8
    except OSError:
        return False


@dataclass(frozen=True)
class Checkpoint:
    path: Path
    prefix: tuple[str, ...]   # signatures of the compared statements before the save


def full_deck(deck_file: Path) -> Path:
    """Where a restarted case keeps the full deck its run stands for."""
    return deck_file.with_name(f"{deck_file.stem}.full{deck_file.suffix}")


def checkpoints(deck_file: Path) -> list[Checkpoint]:
    """The complete structures a finished, stopped or failed case saved, with the steps before each.

    `deck_file` is the case's deck; a restarted case is read from its full deck (`*.full.*`), and
    only saves after its restart point count. A name saved twice is skipped: its file holds
    whichever save ran last.
    """
    full = full_deck(deck_file)
    source = full if full.is_file() else deck_file
    try:
        text = source.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    begin = 0
    if RESTART_MARK in text:
        before = text.split(RESTART_MARK, 1)[0]
        begin = len(cards(before)[1])
    statements = cards(text)[1]
    names = [card.output for card in statements if card.output]
    folder = deck_file.parent.resolve()
    found, prefix = [], []
    for index, card in enumerate(statements):
        name = card.output
        if name and index >= begin and names.count(name) == 1 and prefix:
            path = (folder / name).resolve()
            if path.is_relative_to(folder) and path.suffix.lower() == ".str" and complete_structure(path):
                found.append(Checkpoint(path, tuple(prefix)))
        elif card.compared:
            prefix.append(card.signature)
    return found


def restart_point(rendered: str, checkpoint: Checkpoint) -> Card | None:
    """The statement of the marked rendered deck that the checkpoint was saved after, if it matches."""
    statements = [card for card in cards(rendered)[1] if card.compared]
    count = len(checkpoint.prefix)
    if len(statements) < count or tuple(card.signature for card in statements[:count]) != checkpoint.prefix:
        return None
    return statements[count - 1]


def restart_deck(rendered: str, point: Card, note: str, *, stop: int | None = None,
                 checkpoint: str | None = None) -> tuple[str, str]:
    """(the deck that runs, the full deck it stands for) for a restart after `point`.

    The run deck replays the setup cards before the point, loads the checkpoint, then runs the rest
    (or up to editor line `stop`, saving `checkpoint` there, when `stop` is given).
    The full deck is the unmarked rendered deck with a restart marker at the cut; checkpoints() reads
    it so a restarted run's own saves can be restarted from in turn.
    """
    lines, statements = cards(rendered)
    replay = []
    for card in statements:
        if card.end > point.end:
            break
        if card.kind == "state" or (card.command in {"set", "unset"}):
            replay.extend(lines[card.start:card.end])
        elif card.kind == "shell":
            raise ValueError(f"Line {card.first}: a restart cannot replay `{card.command}` before the checkpoint.")
        elif card.kind == "unknown":
            raise ValueError(f"Line {card.first}: `{card.text.split()[0]}` is not a SUPREM4 command, so the "
                             "restart cannot tell whether the checkpoint holds its effect.")
    following = next((card for card in statements if card.start >= point.end and card.compared), None)
    if following is not None and following.command == "diffuse" and continues(following):
        raise ValueError(f"Line {following.first} continues the diffusion before the checkpoint (diffuse ... "
                         "continue), whose time-step history a structure file does not hold. Restart from a "
                         "checkpoint saved after the whole diffusion sequence.")
    if stop is not None:
        if stop <= point.last:
            raise ValueError(f"Stop line ({stop}) must be after the checkpoint line ({point.last}).")
        last_card = max((card for card in statements if card.start >= point.end and card.first <= stop),
                        key=lambda card: card.end, default=None)
        if last_card is None:
            raise ValueError(f"There is no process step between line {point.last} and line {stop}.")
        rest = list(lines[point.end:last_card.end])
        while rest and not rest[-1].strip():
            rest.pop()
        save_name = checkpoint or f"run-to-line-{stop}.str"
        rest.extend(["", f"# Run to line {stop}: save the structure here.", f"structure outfile={save_name}"])
    else:
        rest = lines[point.end:]
    run = ["# " + note, "# Setup cards replayed before loading the checkpoint (a structure file does not hold them):",
           *replay, f"structure infile={RESTART_FILE}", *rest]
    full = [*lines[:point.end], RESTART_MARK, *rest]
    return "\n".join(run) + "\n", "\n".join(full) + "\n"
