import zipfile
from types import SimpleNamespace

import pandas as pd
import pytest

from lifelines_transform.config import Config
from lifelines_transform.emx1 import upload as emx1_upload
from lifelines_transform.emx1.transform import Transform
from tools.synthetic import generate

TABLES = {'age_group', 'assessment', 'gender_group', 'section', 'sub_section', 'subsection_variable', 'tree',
          'variable', 'variable_enum', 'variant', 'who', 'who_when'}


@pytest.fixture
def config(tmp_path):
    generate(tmp_path / 'source', scale=0.01)
    return Config(molgenis_url='http://test', molgenis_token='secret', target_dir=tmp_path / 'generated')


def edit(folder, filename, change):
    frame = pd.read_csv(folder / filename, dtype=str, keep_default_na=False)
    change(frame).to_csv(folder / filename, index=False)


def run(config):
    Transform(config, config.target_dir.parent / 'source').transform_data()
    return {path.stem: pd.read_csv(path, sep='\t', dtype=str, keep_default_na=False)
            for path in config.target_dir.glob('*.tsv')}


def test_output_matches_the_emx1_model(config):
    tables = run(config)
    assert set(tables) == TABLES
    model = pd.read_csv(emx1_upload.PROJECT_DIR / 'meta' / 'emx1' / 'attributes.tsv', sep='\t', dtype=str)
    for name, table in tables.items():
        assert set(table) <= set(model[model['entity'] == name]['name'])


def test_references_are_whole_numbers(config):
    tables = run(config)
    assert set(tables['variable']['subvariable_of']) - {''} <= set(tables['variable']['id'])
    assert set(tables['subsection_variable']['subsection_id']) <= set(tables['sub_section']['id'])
    assert set(tables['who_when']['ll_nr']) <= set(tables['who']['ll_nr'])


def test_text_none_is_kept(config):
    edit(config.target_dir.parent / 'source', 'variable.csv',
         lambda frame: frame.assign(LABEL=['None', 'NA'] + ['x'] * (len(frame) - 2)))
    assert run(config)['variable']['label'].to_list()[:3] == ['None', '', 'x']


def test_malformed_line_is_only_skipped_in_debug_mode(config):
    with open(config.target_dir.parent / 'source' / 'assessment.csv', 'a') as file:
        file.write('999,too,many,columns\n')
    with pytest.raises(pd.errors.ParserError):
        run(config)
    config.debug_mode = True
    with pytest.warns(pd.errors.ParserWarning):
        assert '999' not in set(run(config)['assessment']['id'])


@pytest.fixture
def upload(config, tmp_path, monkeypatch):
    monkeypatch.setattr(emx1_upload.polling, 'poll', lambda target, **_: target())
    config.target_dir.mkdir()
    (config.target_dir / 'who.tsv').write_text('ll_nr\n0\n')
    result = emx1_upload.Upload(config)
    result.zip_src = tmp_path / 'lifelines.zip'
    return result


def respond(monkeypatch, status):
    monkeypatch.setattr(emx1_upload.requests, 'post', lambda url, **_: SimpleNamespace(
        text='/api/v2/sys_ImportRun/1', raise_for_status=lambda: None))
    monkeypatch.setattr(emx1_upload.requests, 'get', lambda url, **_: SimpleNamespace(
        json=lambda: {'status': status}, raise_for_status=lambda: None))


def test_zip_contains_data_and_model(upload):
    upload.zip_transformed_data()
    with zipfile.ZipFile(upload.zip_src) as archive:
        assert set(archive.namelist()) == {'who.tsv', 'attributes.tsv'}


def test_failed_import_is_an_error(upload, monkeypatch):
    upload.zip_transformed_data()
    respond(monkeypatch, 'FINISHED')
    upload.upload_transformed_data_zip()
    respond(monkeypatch, 'FAILED')
    with pytest.raises(Exception, match='failed to import'):
        upload.upload_transformed_data_zip()
