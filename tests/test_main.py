import json

import pytest

from lifelines_transform import main
from lifelines_transform.config import Config


@pytest.fixture
def run(tmp_path, monkeypatch):
    calls = []
    (tmp_path / 'catalog' / '20260101').mkdir(parents=True)
    monkeypatch.setattr(main, 'refresh_emx1', lambda config, folder: calls.append(('emx1', folder.name)))
    monkeypatch.setattr(main, 'refresh_emx2', lambda config, folder: calls.append(('emx2', folder.name)))

    def run_with(molgenis, command='refresh'):
        path = tmp_path / 'config.json'
        path.write_text(json.dumps({
            'actions': {'download': False}, 'molgenis': molgenis, 'src_dir': str(tmp_path / 'catalog')}))
        return main.main([command, '--config', str(path)]), calls
    return run_with


@pytest.mark.parametrize('molgenis, expected', [
    ({}, 'emx1'), ({'version': 'emx1'}, 'emx1'), ({'version': 'emx2'}, 'emx2')])
def test_version_selects_the_target(run, molgenis, expected):
    assert run(molgenis) == (0, [(expected, '20260101')])


def test_unknown_version_is_rejected(run):
    assert run({'version': 'emx3'}) == (1, [])


def test_setup_is_rejected_for_emx1(run):
    assert run({'version': 'emx1'}, 'setup') == (1, [])


def test_debug_mode_never_uploads_to_emx1(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'Upload', lambda config: pytest.fail('uploaded'))
    config = Config(debug_mode=True, actions={'transform': False})
    main.refresh_emx1(config, tmp_path)
