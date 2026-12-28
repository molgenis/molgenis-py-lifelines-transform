import csv
import io
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger('transform')

SOURCE_COLUMNS = {
    'agegroup.csv': ['AGEGROUP_ID', 'LABEL'],
    'gender.csv': ['GENDER_ID', 'LABEL'],
    'assessment.csv': ['ASSESSMENT_ID', 'NAME'],
    'variant.csv': ['VARIANT_ID', 'NAME', 'ASSESSMENT_ID'],
    'variable.csv': [
        'VARIABLE_ID', 'VARIABLE_NAME', 'LABEL', 'SUBVARIABLE_OF', 'DEFINITION_EN', 'DEFINITION_NL',
        'SECTION_NAME', 'SUBSECTION_NAME', 'ALT_SECTION_NAME', 'ALT_SUBSECTION_NAME', 'WIKI_HYPERLINK'
    ],
    'variable-enumeration.csv': ['VARIABLE_ID', 'ENUMERATION_CODE', 'ENUMERATION_NL', 'ENUMERATION_EN'],
    'whatwhen.csv': ['VARIABLE_ID', 'VARIANT_ID'],
    'who.csv': [
        'PARTICIPANT_ID', 'GENDER', 'AGE_GROUP_AT1A', 'AGE_GROUP_AT2A', 'AGE_GROUP_AT3A', 'DATE_OF_BIRTH',
        'SUBCOHORTDAG3', 'SUBCOHORTDEEP', 'SUBCOHORTGWAS', 'SUBCOHORTUGLI'
    ],
    'whowhen.csv': ['PARTICIPANT_ID', 'VARIANT_ID'],
}


class SourceDataError(Exception):
    pass


class Source:
    """The raw Lifelines csv files, read as text so that ids and codes are never changed."""

    def __init__(self, folder, allow_missing_label=False):
        self.folder = Path(folder)
        self.allow_missing_label = allow_missing_label

    def read(self, filename):
        path = self.folder / filename
        if not path.is_file():
            raise SourceDataError('Missing source file: %s' % path)
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
        if filename == 'variable.csv' and 'LABEL' not in frame and self.allow_missing_label:
            log.warning('[transform] variable.csv has no LABEL column, labels will be empty')
            frame['LABEL'] = ''
        missing = [column for column in SOURCE_COLUMNS[filename] if column not in frame]
        if missing:
            raise SourceDataError('%s misses columns: %s' % (filename, ', '.join(missing)))
        if frame.empty:
            raise SourceDataError('%s has no rows' % filename)
        return frame[SOURCE_COLUMNS[filename]].apply(lambda column: column.str.strip())


def encode_list(values):
    """Encode values as one EMX2 array cell. Values that contain a comma are quoted."""
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator='').writerow(values)
    return buffer.getvalue()


def _check_unique(frame, columns, filename):
    duplicates = frame[frame.duplicated(columns)]
    if not duplicates.empty:
        raise SourceDataError('%s has %d duplicate keys (%s), for example: %s' % (
            filename, len(duplicates), ', '.join(columns), duplicates.iloc[0][columns].to_list()))


def _check_reference(values, allowed, description):
    unknown = sorted(set(values) - set(allowed) - {''})
    if unknown:
        raise SourceDataError('%s: %d unknown values, for example: %s' % (description, len(unknown), unknown[:5]))


def _map_codes(column, codes, description):
    _check_reference(column, codes, description)
    return column.map({**codes, '': ''})


def _section_pairs(variable):
    """All (section, subsection, variable) combinations, for the main and the alternative location."""
    columns = {'SECTION_NAME': 'section', 'SUBSECTION_NAME': 'subsection', 'VARIABLE_ID': 'variable'}
    main = variable[list(columns)].rename(columns=columns)
    alternative_columns = {
        'ALT_SECTION_NAME': 'section', 'ALT_SUBSECTION_NAME': 'subsection', 'VARIABLE_ID': 'variable'
    }
    alternative = variable[list(alternative_columns)].rename(columns=alternative_columns)
    pairs = pd.concat([main, alternative])
    return pairs[(pairs['section'] != '') & (pairs['subsection'] != '')].drop_duplicates()


def _group_lists(frame, key, value, sort_key=None):
    unique = frame[[key, value]].drop_duplicates()
    return unique.groupby(key)[value].agg(lambda values: encode_list(sorted(values, key=sort_key)))


def transform_labels(frame, label_column='LABEL'):
    return pd.DataFrame({'name': frame[label_column], 'order': range(1, len(frame) + 1)})


def transform_subsections(variable, pairs):
    subsections = _group_lists(pairs, 'subsection', 'section').rename('sections').reset_index()
    subsections = subsections.rename(columns={'subsection': 'name'})
    # The wiki link of a variable describes its main subsection, not the alternative one.
    wiki = variable[variable['WIKI_HYPERLINK'] != ''].drop_duplicates('SUBSECTION_NAME')
    wiki = wiki.set_index('SUBSECTION_NAME')['WIKI_HYPERLINK']
    subsections['wiki'] = subsections['name'].map(wiki).fillna('')
    return subsections


def transform_variables(variable, pairs, what_when):
    result = variable.rename(columns={
        'VARIABLE_ID': 'id', 'VARIABLE_NAME': 'name', 'LABEL': 'label', 'DEFINITION_EN': 'definition_en',
        'DEFINITION_NL': 'definition_nl', 'SUBVARIABLE_OF': 'subvariable_of'
    })
    result['subsections'] = result['id'].map(_group_lists(pairs, 'variable', 'subsection')).fillna('')
    result['variants'] = result['id'].map(_group_lists(what_when, 'VARIABLE_ID', 'VARIANT_ID', int)).fillna('')
    return result[['id', 'name', 'label', 'definition_en', 'definition_nl', 'subsections', 'variants',
                   'subvariable_of']]


def transform_who(who, who_when, genders, age_groups):
    """Replace the participant id by a row number, so that no source identifier leaves this function."""
    unknown = ~who_when['PARTICIPANT_ID'].isin(who['PARTICIPANT_ID'])
    if unknown.any():
        log.warning('[transform] skipped %d whowhen.csv rows of participants that are not in who.csv', unknown.sum())
    variants = _group_lists(who_when[~unknown], 'PARTICIPANT_ID', 'VARIANT_ID', int)
    return pd.DataFrame({
        'll_nr': range(len(who)),
        'gender_group': _map_codes(who['GENDER'], genders, 'who.csv GENDER'),
        'age_group_at_1a': _map_codes(who['AGE_GROUP_AT1A'], age_groups, 'who.csv AGE_GROUP_AT1A'),
        'age_group_at_2a': _map_codes(who['AGE_GROUP_AT2A'], age_groups, 'who.csv AGE_GROUP_AT2A'),
        'age_group_at_3a': _map_codes(who['AGE_GROUP_AT3A'], age_groups, 'who.csv AGE_GROUP_AT3A'),
        'year_of_birth': who['DATE_OF_BIRTH'],
        'subcohortgwas_group': who['SUBCOHORTGWAS'],
        'subcohortugli_group': who['SUBCOHORTUGLI'],
        'subcohortdeep_group': who['SUBCOHORTDEEP'],
        'subcohortdag3_group': who['SUBCOHORTDAG3'],
        'variants': who['PARTICIPANT_ID'].map(variants).fillna(''),
    })


def _validate(tables):
    for filename, key in {
        'assessment.csv': ['ASSESSMENT_ID'],
        'variant.csv': ['VARIANT_ID'],
        'variable.csv': ['VARIABLE_ID'],
        'variable-enumeration.csv': ['VARIABLE_ID', 'ENUMERATION_CODE'],
        'who.csv': ['PARTICIPANT_ID'],
    }.items():
        _check_unique(tables[filename], key, filename)

    variants = tables['variant.csv']['VARIANT_ID']
    variables = tables['variable.csv']['VARIABLE_ID']
    _check_reference(tables['variant.csv']['ASSESSMENT_ID'], tables['assessment.csv']['ASSESSMENT_ID'],
                     'variant.csv ASSESSMENT_ID')
    _check_reference(tables['variable.csv']['SUBVARIABLE_OF'], variables, 'variable.csv SUBVARIABLE_OF')
    _check_reference(tables['variable-enumeration.csv']['VARIABLE_ID'], variables,
                     'variable-enumeration.csv VARIABLE_ID')
    _check_reference(tables['whatwhen.csv']['VARIABLE_ID'], variables, 'whatwhen.csv VARIABLE_ID')
    _check_reference(tables['whatwhen.csv']['VARIANT_ID'], variants, 'whatwhen.csv VARIANT_ID')
    _check_reference(tables['whowhen.csv']['VARIANT_ID'], variants, 'whowhen.csv VARIANT_ID')


def transform(source):
    """Return the EMX2 tables as a dict of table name to DataFrame."""
    raw = {filename: source.read(filename) for filename in SOURCE_COLUMNS}
    _validate(raw)

    # EMX1 already showed the gender in lower case, orders use the capitalised name.
    raw['gender.csv']['LABEL'] = raw['gender.csv']['LABEL'].str.capitalize()
    genders = dict(raw['gender.csv'].itertuples(index=False))
    age_groups = dict(raw['agegroup.csv'].itertuples(index=False))
    pairs = _section_pairs(raw['variable.csv'])

    tables = {
        'Age group': transform_labels(raw['agegroup.csv']),
        'Gender': transform_labels(raw['gender.csv']),
        'Assessment': raw['assessment.csv'].rename(columns={'ASSESSMENT_ID': 'id', 'NAME': 'name'}),
        'Variant': raw['variant.csv'].rename(
            columns={'VARIANT_ID': 'id', 'NAME': 'name', 'ASSESSMENT_ID': 'assessment_id'}),
        'Section': pd.DataFrame({'name': sorted(pairs['section'].unique())}),
        'Subsection': transform_subsections(raw['variable.csv'], pairs),
        'Variable': transform_variables(raw['variable.csv'], pairs, raw['whatwhen.csv']),
        'Variable enum': raw['variable-enumeration.csv'].rename(columns={
            'VARIABLE_ID': 'variable', 'ENUMERATION_CODE': 'code', 'ENUMERATION_NL': 'label_nl',
            'ENUMERATION_EN': 'label_en'
        }),
        'Who': transform_who(raw['who.csv'], raw['whowhen.csv'], genders, age_groups),
    }
    for name, table in tables.items():
        log.info('[transform] %s: %d rows', name, len(table))
    return tables
