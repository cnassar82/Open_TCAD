#!/usr/bin/env python3
"""New project (workbench/new_project.py): folder layout, mask cards from the GDS, and a deck that renders."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()   # before tcad_paths is imported
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem4/tools')]
import gdstk  # noqa: E402
import maskdeck  # noqa: E402
import new_project  # noqa: E402

LYP = """<?xml version="1.0" encoding="utf-8"?>
<layer-properties>
 <properties><source>1/0@1</source><name>ACTIVE 1/0</name></properties>
 <properties><source>2/0@1</source><name>poly gate</name></properties>
</layer-properties>
"""


def make_gds(folder):
    library = gdstk.Library(unit=1e-6)
    cell = library.new_cell('NMOS')
    cell.add(gdstk.rectangle((1, -1), (5, 1), layer=1))
    cell.add(gdstk.rectangle((2.8, -2), (3.2, 2), layer=2))
    cell.add(gdstk.rectangle((0, -1), (0.5, 1), layer=7, datatype=3))
    gds = folder / 'chip.gds'
    library.write_gds(str(gds))
    gds.with_suffix('.lyp').write_text(LYP, encoding='utf-8')
    return gds


def main():
    tmp = Path(tempfile.mkdtemp())
    (tmp / 'src').mkdir()
    gds = make_gds(tmp / 'src')

    # Mask project: deck, layout/ (GDS, .lyp, devices.json) and genius/.
    deck = new_project.create_project(tmp / 'chip', gds)
    folder = deck.parent
    assert deck.name == 'process.in' and (folder / 'genius').is_dir()
    assert (folder / 'layout/chip.gds').is_file() and (folder / 'layout/chip.lyp').is_file()
    assert json.loads((folder / 'layout/devices.json').read_text()) == {'gds': 'chip.gds', 'devices': {}}
    text = deck.read_text()
    assert text.startswith('#| # chip\n')
    layers = maskdeck.parse_layers(text)
    # .lyp names where the first word is a name, else L<layer>[_<datatype>].
    assert {name: layer.gds for name, layer in layers.items()} == {
        'ACTIVE': (1, 0), 'POLY': (2, 0), 'L7_3': (7, 3)}, layers

    # A device added the way the Devices dialog saves it renders to plain SUPREM cards.
    devices = folder / 'layout/devices.json'
    devices.write_text(json.dumps({'gds': 'chip.gds', 'devices': {
        'nmos': {'cell': 'NMOS', 'cut': [[0, 0], [6, 0]]}}}))
    layout = maskdeck.load_layout(devices, 'nmos', {n: layer.gds for n, layer in layers.items()})
    rendered, _ = maskdeck.render(text, layout)
    assert 'line x loc=0 spac=0.1 tag=left' in rendered and 'tag=right' in rendered, rendered
    assert 'etch photoresist start x=1' in rendered, rendered     # the example mask step, opening at x 1..5
    cards = [line.split()[0] for line in rendered.splitlines() if line.strip() and not line.startswith('#')]
    assert 'mask' not in cards and 'maskgrid' not in cards, cards

    # Plain project: no layout folder, a runnable deck with its own line x cards.
    plain = new_project.create_project(tmp / 'plain')
    assert not (plain.parent / 'layout').exists() and (plain.parent / 'genius').is_dir()
    assert 'tag=left' in plain.read_text() and not maskdeck.parse_layers(plain.read_text())

    # Refusals: a non-empty folder, a bad name, a missing GDS.
    for folder_, layout_, fragment in ((tmp / 'chip', gds, 'not empty'), (tmp / 'my chip', None, 'no spaces'),
                                       (tmp / 'x', tmp / 'none.gds', 'not found')):
        try:
            new_project.create_project(folder_, layout_)
        except ValueError as error:
            assert fragment in str(error), (fragment, error)
        else:
            raise AssertionError(f'expected a refusal with {fragment!r}')
    assert not (tmp / 'x').exists()

    # Persistent projects directory precedence and per-project runs/ folders.
    import tcad_paths
    import runner

    saved_env = {k: os.environ.pop(k, None) for k in ('TCAD_PROJECTS', 'TCAD_RUNS')}
    orig_install = tcad_paths.INSTALL_CONFIG_FILE
    try:
        tcad_paths.INSTALL_CONFIG_FILE = tmp / 'install.json'
        # 1. Default is ~/tcad_projects
        assert tcad_paths.projects_dir() == (Path.home() / 'tcad_projects').absolute()
        # 2. Install-time default (install.json from install.sh --projects)
        install_projects = tmp / 'installed_projects'
        tcad_paths.INSTALL_CONFIG_FILE.write_text(json.dumps({'projects': str(install_projects)}), encoding='utf-8')
        assert tcad_paths.projects_dir() == install_projects.absolute()
        # 3. User Settings overrides install-time default
        settings_projects = tmp / 'settings_projects'
        tcad_paths.save_settings({'projects': str(settings_projects)})
        assert tcad_paths.projects_dir() == settings_projects.absolute()
        # 4. Environment variable overrides Settings
        env_projects = tmp / 'env_projects'
        os.environ['TCAD_PROJECTS'] = str(env_projects)
        assert tcad_paths.projects_dir() == env_projects.absolute()
        os.environ.pop('TCAD_PROJECTS')
        tcad_paths.save_settings({})

        # Per-project runs/ subfolder for process.in and genius/<dev>.inp
        proj = tmp / 'chip'
        dev_file = proj / 'genius/nmos.inp'
        dev_file.write_text('# test\n', encoding='utf-8')
        assert tcad_paths.project_dir(proj / 'process.in') == proj.absolute()
        assert tcad_paths.project_dir(dev_file) == proj.absolute()
        assert tcad_paths.project_runs_dir(proj / 'process.in') == (proj / 'runs').absolute()
        assert tcad_paths.project_runs_dir(dev_file) == (proj / 'runs').absolute()

        # prepare_batch writes into <project>/runs/<stamp>-<stem> by default
        batch_dir, _ = runner.prepare_batch(plain, plain.read_text(), 'SUPREM4', [{}], [])
        assert batch_dir.parent == (plain.parent / 'runs').absolute(), batch_dir

        # TCAD_RUNS overrides per-project runs/
        override_runs = tmp / 'global_runs'
        os.environ['TCAD_RUNS'] = str(override_runs)
        assert tcad_paths.project_runs_dir(proj / 'process.in') == override_runs.absolute()
        os.environ.pop('TCAD_RUNS')

        # ensure_example_project copies once and never overwrites existing edits/runs
        ex_src = tmp / 'shipped/demo'
        (ex_src / 'genius').mkdir(parents=True)
        (ex_src / 'process.in').write_text('# shipped v1\n', encoding='utf-8')
        (ex_src / 'runs').mkdir()
        (ex_src / 'runs/old.str').write_text('ignored\n', encoding='utf-8')
        user_projects = tmp / 'user_projects'
        working, copied = new_project.ensure_example_project(ex_src, user_projects)
        assert copied and working == user_projects / 'demo/process.in'
        assert working.read_text() == '# shipped v1\n'
        assert not (user_projects / 'demo/runs').exists()
        # User edits the project and a new version ships updated example: user copy is preserved
        working.write_text('# user edits\n', encoding='utf-8')
        (ex_src / 'process.in').write_text('# shipped v2\n', encoding='utf-8')
        working2, copied2 = new_project.ensure_example_project(ex_src, user_projects)
        assert not copied2 and working2 == working
        assert working2.read_text() == '# user edits\n'

        # file_dialogs helpers: creating subfolders and resolving save targets
        import file_dialogs
        created = file_dialogs.create_folder(user_projects, 'my_sub/nested')
        assert created.is_dir() and created == user_projects / 'my_sub/nested'
        for bad in ('', '   ', '../escape', '/abs/path'):
            try:
                file_dialogs.create_folder(user_projects, bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f'expected ValueError for folder name {bad!r}')
        assert file_dialogs.resolve_save_target(created, 'deck', '.in') == created / 'deck.in'
        assert file_dialogs.resolve_save_target(created, 'deck.inp', '.in') == created / 'deck.inp'

        # local_suprem_inputs auto-stages deposit/etch file=, source, and structure infile=
        (proj / 'custom.mod').write_text('# mod\n', encoding='utf-8')
        (proj / 'seed.str').write_text('v\n', encoding='utf-8')
        (proj / 'contour.dat').write_text('0 0\n', encoding='utf-8')
        sample_deck = 'source custom.mod\nstructure infile=seed.str\ndeposit resist file=contour.dat\n'
        staged = runner.local_suprem_inputs(proj / 'process.in', sample_deck)
        assert set(staged) == {proj / 'custom.mod', proj / 'seed.str', proj / 'contour.dat'}, staged
    finally:
        tcad_paths.INSTALL_CONFIG_FILE = orig_install
        for k, v in saved_env.items():
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)

    print('new project: folder layout, mask cards, rendering, refusals, persistent projects & per-project runs OK')


if __name__ == '__main__':
    main()
