#!/usr/bin/env python3
"""Workbench run-to-line and restart-from-checkpoint, against the real SUPREM4 binary.

A deck run to a line and then restarted from the structure it saved must end in the same structure
as the deck run straight through. Restart is offered only while the steps before the checkpoint are
unchanged.
"""
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
CONFIG = tempfile.mkdtemp()
os.environ['XDG_CONFIG_HOME'] = CONFIG   # before tcad_paths is imported: settings go to a scratch folder
sys.path[:0] = [str(ROOT / 'workbench')]
import deck_points  # noqa: E402
import runner  # noqa: E402

DECK = (ROOT / 'workbench' / 'templates' / 'starter.in').read_text().replace(
    'diffuse time=60 temp=1000', 'diffuse time={{anneal=20}} temp=1000')


def line_of(deck, text):
    return next(n for n, line in enumerate(deck.splitlines(), 1) if line.strip().startswith(text))


def run(path, deck, folder, **options):
    batch_folder, batch = runner.prepare_batch(path, deck, 'SUPREM4', [runner.factors(deck)], [],
                                               destination=folder, **options)
    job = runner.Job(batch_folder, batch)
    deadline = time.monotonic() + 600
    while not job.done:
        assert time.monotonic() < deadline, 'SUPREM4 run timed out'
        job.tick()
        time.sleep(0.05)
    case = batch['cases'][0]
    assert case['status'] == 'Completed', (case, (batch_folder / 'case-001' / 'run.log').read_text()[-3000:])
    return batch_folder.name, batch


def nodes(path):
    """The solution values of a structure file, by node."""
    values = {}
    for line in path.read_text().splitlines():
        if line.startswith('n '):
            words = line.split()
            values[int(words[1])] = [float(value) for value in words[3:]]
    return values


def same_structure(a, b):
    first, second = nodes(a), nodes(b)
    assert first.keys() == second.keys(), (len(first), len(second))
    worst = max(abs(x - y) / max(abs(x), abs(y), 1e-30)
                for key in first for x, y in zip(first[key], second[key]) if abs(x) > 1 or abs(y) > 1)
    return worst


def unit_checks():
    polygon = line_of(DECK, 'etch continue         x=2.0 y=-3.0')
    done = line_of(DECK, 'etch done')
    assert deck_points.run_to_line(DECK, polygon) == done          # a polygon etch is never cut
    assert deck_points.run_to_line(DECK, done + 1) == done          # blank line: the step above
    try:
        deck_points.run_to_line(DECK, line_of(DECK, 'region'))
        raise AssertionError('a run to a line before initialize must be refused')
    except ValueError:
        pass
    assert deck_points.command_name('interst') == 'interstitial' and deck_points.command_name('st') is None
    assert deck_points.strip(deck_points.annotate(DECK)) == DECK.rstrip('\n') + '\n'
    # A restart just before `diffuse ... continue` is refused: the time-step history is not in a .str.
    chain = 'initialize boron conc=1e15\nmethod fermi\ndiffuse time=5 temp=1000\nstructure outfile=mid.str\n' \
            'diffuse time=5 temp=1000 continue\n'
    marked = deck_points.annotate(chain)
    point = [card for card in deck_points.cards(marked)[1] if card.compared][-2]
    try:
        deck_points.restart_deck(marked, point, '')
        raise AssertionError('a restart inside a diffuse continue chain must be refused')
    except ValueError as error:
        assert 'continue' in str(error)
    run_deck, _ = deck_points.restart_deck(marked, deck_points.cards(marked)[1][0], '')
    assert 'method fermi' in run_deck and 'structure infile=' in run_deck   # setup replayed in front of the load
    # Restart with a stop line: refuses stop <= checkpoint line, truncates and saves when stop > checkpoint line.
    try:
        deck_points.restart_deck(marked, deck_points.cards(marked)[1][0], '', stop=1)
        raise AssertionError('stop <= checkpoint line must be refused')
    except ValueError as error:
        assert 'after the checkpoint' in str(error)
    partial_run, partial_full = deck_points.restart_deck(
        marked, deck_points.cards(marked)[1][0], 'to line 3', stop=3, checkpoint='run-to-line-3.str')
    assert 'diffuse time=5 temp=1000' in partial_run and 'continue' not in partial_run
    assert partial_run.rstrip().endswith('structure outfile=run-to-line-3.str')
    assert deck_points.RESTART_MARK in partial_full and 'structure outfile=run-to-line-3.str' in partial_full
    with tempfile.TemporaryDirectory() as tmp:
        good = Path(tmp) / 'a.str'
        good.write_text('v x\nD 2 3 3\nn 1 1 1.0\nI 1  0\nG 1 2\n')
        assert deck_points.complete_structure(good)
        good.write_text('v x\nD 2 3 3\nn 1 1 1.0\nn 2 1')
        assert not deck_points.complete_structure(good)


def mask_flows():
    """Markers must not change what any device of a shipped mask flow renders to."""
    import maskdeck
    from device_layouts import find_devices_file
    count = 0
    for flow in ('rit_pmos150', 'rit_subcmos2014', 'rit_advcmos2014', 'ucbcmos161'):
        path = ROOT / 'decks' / flow / 'process.in'
        deck, layout = path.read_text(), find_devices_file(path)
        values = runner.factors(deck)
        for device, spec in maskdeck.read_devices(layout)[1].items():
            if not isinstance(spec, dict) or ('cut' not in spec and 'point' not in spec):
                continue
            plain, _ = runner.render_masks(runner.render_deck(deck, values), layout, device, {})
            marked, _ = runner.render_case(deck, {**values, 'device': device}, layout, {})
            assert deck_points.strip(marked) == plain.rstrip('\n') + '\n', (flow, device)
            unknown = [card.text for card in deck_points.cards(marked)[1] if card.kind == 'unknown']
            assert not unknown, (flow, device, unknown[:3])
            count += 1
    print(f'markers leave all {count} shipped mask-flow device decks unchanged')


def main():
    unit_checks()
    mask_flows()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        path = tmp / 'diode.in'
        batches = {}
        key, batch = run(path, DECK, tmp / 'full')
        batches[key] = batch
        full = tmp / key / 'case-001' / 'my_diode.str'

        stop = deck_points.run_to_line(DECK, line_of(DECK, 'etch photores all'))
        name = f'run-to-line-{stop}.str'
        key, batch = run(path, DECK, tmp / 'partial', meta={'run_to': stop},
                         cut=lambda i, values, rendered, case_dir: deck_points.truncate(rendered, stop, name))
        batches[key] = batch
        partial = (tmp / key / 'case-001' / 'diode.in').read_text()
        assert 'diffuse time=20' not in partial and partial.rstrip().endswith(f'structure outfile={name}')

        # An edit after the checkpoint keeps it; an edit before it does not.
        edited = DECK.replace('{{anneal=20}}', '{{anneal=25}}')
        options, _ = runner.restart_options(path, edited, batches, runs=tmp)
        option = next(o for o in options if o.name == name)
        assert option.line == stop and not option.problem and len(option.cases) == 1
        before = DECK.replace('dose=1e15 energy=100', 'dose=2e15 energy=100')
        options, skipped = runner.restart_options(path, before, batches, runs=tmp)
        assert not options and skipped == 2, (options, skipped)

        key, batch = run(path, DECK, tmp / 'restart', cut=runner.restart_cut(path.name, next(
            o for o in runner.restart_options(path, DECK, batches, runs=tmp)[0] if o.name == name).cases))
        batches[key] = batch
        restarted = tmp / key / 'case-001'
        deck = (restarted / 'diode.in').read_text()
        assert 'implant' not in deck and 'initialize' not in deck and 'structure infile=restart-checkpoint.str' in deck
        error = same_structure(full, restarted / 'my_diode.str')
        print(f'restart vs straight run: worst relative difference {error:.3g}')
        assert error < 1e-6, error

        # A restarted run's own saves can be restarted from in turn.
        options, _ = runner.restart_options(path, DECK, batches, runs=tmp)
        assert any(o.batch == key and o.name == 'my_diode.str' for o in options), options

        # Restart from a checkpoint AND stop at a later line (saving run-to-line-N.str, which can also be chained).
        mid_stop = deck_points.run_to_line(DECK, line_of(DECK, 'diffuse time={{anneal=20}}'))
        mid_name = f'run-to-line-{mid_stop}.str'
        opt_partial = next(o for o in runner.restart_options(path, DECK, batches, runs=tmp)[0] if o.name == name)
        key_mid, batch_mid = run(
            path, DECK, tmp / 'restart-to-line', meta={'run_to': mid_stop},
            cut=runner.restart_cut(path.name, opt_partial.cases, stop=mid_stop, checkpoint=mid_name),
        )
        batches[key_mid] = batch_mid
        mid_dir = tmp / key_mid / 'case-001'
        mid_deck = (mid_dir / 'diode.in').read_text()
        assert 'my_diode.str' not in mid_deck and mid_deck.rstrip().endswith(f'structure outfile={mid_name}')
        assert not (mid_dir / 'my_diode.str').exists() and (mid_dir / mid_name).is_file()
        assert same_structure(full, mid_dir / mid_name) < 1e-6
        options, _ = runner.restart_options(path, DECK, batches, runs=tmp)
        assert any(o.batch == key_mid and o.name == mid_name and o.line == mid_stop for o in options), options
    print('deck points: run to line, restart, restart-to-line, matching, chaining OK')


if __name__ == '__main__':
    main()
