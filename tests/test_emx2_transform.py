import csv

import pandas as pd
import pytest

from lifelines_transform.emx2.transform import Source, SourceDataError, transform
from lifelines_transform.emx2.upload import UploadError, removed_rows
from tools.synthetic import generate


@pytest.fixture
def folder(tmp_path):
    generate(tmp_path, scale=0.01)
    return tmp_path


def edit(folder, filename, change):
    frame = pd.read_csv(folder / filename, dtype=str, keep_default_na=False)
    change(frame).to_csv(folder / filename, index=False)


def test_subsection_name_with_commas_stays_one_value(folder):
    variable = transform(Source(folder))['Variable'].set_index('id')
    assert next(csv.reader([variable.loc['1', 'subsections']])) == ['Subsection 003', 'Values, beliefs, priorities']


def test_subsection_can_be_in_more_than_one_section(folder):
    def move(frame):
        frame.loc[0, 'SECTION_NAME'] = 'Section 11'
        return frame
    edit(folder, 'variable.csv', move)
    subsection = transform(Source(folder))['Subsection'].set_index('name')
    assert subsection.loc['Values, beliefs, priorities', 'sections'] == 'Section 00,Section 11'


def test_wiki_link_is_not_copied_to_the_alternative_subsection(folder):
    subsection = transform(Source(folder))['Subsection'].set_index('name')
    assert subsection.loc['Subsection 001', 'wiki'] == 'https://wiki.example.org/1'
    assert (subsection['wiki'] != '').sum() == 77


def test_participant_id_is_not_in_the_output(folder):
    who = transform(Source(folder))['Who']
    ids = set(pd.read_csv(folder / 'who.csv', dtype=str)['PARTICIPANT_ID'])
    assert not any(ids & set(who[column].astype(str)) for column in who)


def test_codes_become_names(folder):
    tables = transform(Source(folder))
    assert set(tables['Who']['gender_group']) == {'Male', 'Female'}
    assert set(tables['Who']['age_group_at_3a']) <= {'0-17', '18-64', '65+', ''}


def test_participant_keeps_own_variants(folder):
    who_when = pd.read_csv(folder / 'whowhen.csv', dtype=str)
    participants = pd.read_csv(folder / 'who.csv', dtype=str)['PARTICIPANT_ID']
    who = transform(Source(folder))['Who']
    for row in (0, 7, len(who) - 1):
        expected = set(who_when[who_when['PARTICIPANT_ID'] == participants[row]]['VARIANT_ID'])
        assert set(filter(None, who.loc[row, 'variants'].split(','))) == expected


def test_unknown_variant_is_rejected(folder):
    edit(folder, 'whatwhen.csv', lambda frame: frame.assign(VARIANT_ID='5'))
    with pytest.raises(SourceDataError, match='whatwhen.csv VARIANT_ID'):
        transform(Source(folder))


def test_empty_file_is_rejected(folder):
    edit(folder, 'who.csv', lambda frame: frame.head(0))
    with pytest.raises(SourceDataError, match='no rows'):
        transform(Source(folder))


def test_missing_label_needs_explicit_permission(folder):
    edit(folder, 'variable.csv', lambda frame: frame.drop(columns='LABEL'))
    with pytest.raises(SourceDataError, match='LABEL'):
        transform(Source(folder))
    assert set(transform(Source(folder, allow_missing_label=True))['Variable']['label']) == {''}


def test_removed_rows_are_marked_for_deletion():
    new = pd.DataFrame({'variable': ['1', '2'], 'code': ['1', '1']})
    existing = pd.DataFrame({'variable': ['1', '1', '2'], 'code': ['1', '2', '1']})
    removed = removed_rows('Variable enum', new, existing, 0.5)
    assert removed.to_dict('records') == [{'variable': '1', 'code': '2', 'mg_delete': 'true'}]


def test_large_removal_is_rejected():
    existing = pd.DataFrame({'ll_nr': [str(i) for i in range(10)]})
    with pytest.raises(UploadError, match='removes 9 of 10'):
        removed_rows('Who', pd.DataFrame({'ll_nr': [0]}), existing, 0.2)
