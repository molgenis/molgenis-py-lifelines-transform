"""Generate the small demo data set of the LIFELINES template in MOLGENIS EMX2. All data is made up.

Usage: python -m tools.demo_data <molgenis-emx2 folder>
"""
import random
import sys
import tempfile
from pathlib import Path

from lifelines_transform.emx2.transform import Source, transform
from tools.synthetic import write

PARTICIPANTS = 2000
VARIABLES_PER_SUBSECTION = 12
ONTOLOGIES = ['Age group', 'Gender']
# Name, year in which it was held, share of participants
ASSESSMENTS = [('1a', 2010, 0.98), ('1b', 2011, 0.75), ('1c', 2013, 0.6), ('2a', 2015, 0.7), ('2b', 2016, 0.55),
               ('3a', 2021, 0.3), ('sec', 2012, 0.05), ('covq', 2020, 0.4)]
AGE_ASSESSMENTS = ['1a', '2a', '3a']
TREE = {
    'Demographics': ['Age and gender', 'Education', 'Work and income', 'Household'],
    'Lifestyle & environment': ['Smoking', 'Alcohol use', 'Physical activity', 'Sleep', 'Living environment'],
    'Nutrition': ['Eating habits', 'Dietary supplements', 'Drinks'],
    'Physical state': ['Blood pressure', 'Body measurements', 'Lung function', 'Heart rhythm', 'Blood tests'],
    'Diseases & symptoms': ['Allergies', 'Heart and vessels', 'Diabetes', 'Pain', 'Infections'],
    'Medical treatment': ['Medication use', 'Surgery', 'Health care visits'],
    'Mental health': ['Mood', 'Anxiety', 'Stress', 'Personality'],
    'Wellbeing & subjective health': ['Quality of life', 'Values, beliefs, priorities', 'Social contacts'],
}
# Subsections that are also shown in a second section
EXTRA_SECTIONS = {'Sleep': 'Wellbeing & subjective health', 'Stress': 'Lifestyle & environment'}
MEASURES = ['first measured value', 'last measured value', 'measurement method', 'frequency per week',
            'age at first occurrence', 'present in the past year', 'severity', 'self-reported status',
            'duration in months', 'reason', 'change since the previous assessment', 'remarks']
OPTIONS = {
    'measurement method': [('questionnaire', 'vragenlijst'), ('research centre', 'onderzoekscentrum')],
    'present in the past year': [('yes', 'ja'), ('no', 'nee'), ('unknown', 'onbekend')],
    'severity': [('none', 'geen'), ('mild', 'licht'), ('moderate', 'matig'), ('severe', 'ernstig')],
    'self-reported status': [('good', 'goed'), ('fair', 'redelijk'), ('poor', 'slecht')],
}


def _age_group(age):
    return '' if age < 0 else '1' if age < 18 else '2' if age < 65 else '3'


def _write_variables(folder, rng, variants):
    variables, enums, what_when = [], [], []
    subsections = [(section, name) for section, names in TREE.items() for name in names]
    for index, (section, name) in enumerate(subsections):
        code = ''.join(letter for letter in name.upper() if letter.isalpha())[:8]
        first_id = index * 100 + 1
        for number, measure in enumerate(MEASURES):
            variable_id = first_id + number
            # The last three variables are subvariables of the 'present in the past year' variable.
            parent = first_id + 5 if number in (8, 9, 10) else ''
            alternative = ('', '')
            if name in EXTRA_SECTIONS:
                alternative = (EXTRA_SECTIONS[name], name)
            elif number == 0:
                alternative = subsections[(index + 7) % len(subsections)]
            wiki = 'https://example.org/wiki/%s' % code.lower() if index % 3 == 0 else ''
            variables.append((variable_id, '%s_%02d' % (code, number + 1), '%s: %s' % (name, measure), parent,
                              'Demo variable about %s, %s.' % (name.lower(), measure),
                              'Demovariabele %s nummer %d.' % (code, number + 1), section, name, *alternative, wiki))
            enums += [(variable_id, value, dutch, english)
                      for value, (english, dutch) in enumerate(OPTIONS.get(measure, []), 1)]
            for assessment in rng.sample(range(len(ASSESSMENTS)), rng.randint(1, 5)):
                what_when += [(variable_id, variant) for variant in rng.sample(variants[assessment], rng.randint(1, 3))]
    write(folder, 'variable.csv', [
        'VARIABLE_ID', 'VARIABLE_NAME', 'LABEL', 'SUBVARIABLE_OF', 'DEFINITION_EN', 'DEFINITION_NL', 'SECTION_NAME',
        'SUBSECTION_NAME', 'ALT_SECTION_NAME', 'ALT_SUBSECTION_NAME', 'WIKI_HYPERLINK'], variables)
    write(folder, 'variable-enumeration.csv',
          ['VARIABLE_ID', 'ENUMERATION_CODE', 'ENUMERATION_NL', 'ENUMERATION_EN'], enums)
    write(folder, 'whatwhen.csv', ['VARIABLE_ID', 'VARIANT_ID'], what_when)


def _write_participants(folder, rng, variants):
    who, who_when = [], []
    for participant in range(1, PARTICIPANTS + 1):
        birth = min(2010, max(1920, round(rng.gauss(1966, 17))))
        ages = {}
        for index, (name, year, share) in enumerate(ASSESSMENTS):
            takes_part = birth <= year and rng.random() < share
            if name in AGE_ASSESSMENTS:
                ages[name] = _age_group(year - birth) if takes_part else ''
            if takes_part:
                # Children, adults and elderly each get their own variant of a questionnaire.
                who_when.append((participant, variants[index][int(_age_group(year - birth)) - 1]))
        subcohorts = [str(rng.random() < share).lower() for share in (0.06, 0.02, 0.1, 0.2)]
        who.append((participant, rng.choices('12', [42, 58])[0], *[ages[name] for name in AGE_ASSESSMENTS], birth,
                    *subcohorts))
    write(folder, 'who.csv', [
        'PARTICIPANT_ID', 'GENDER', 'AGE_GROUP_AT1A', 'AGE_GROUP_AT2A', 'AGE_GROUP_AT3A', 'DATE_OF_BIRTH',
        'SUBCOHORTDAG3', 'SUBCOHORTDEEP', 'SUBCOHORTGWAS', 'SUBCOHORTUGLI'], who)
    write(folder, 'whowhen.csv', ['PARTICIPANT_ID', 'VARIANT_ID'], who_when)


def generate_source(folder, seed=1):
    rng = random.Random(seed)
    folder = Path(folder)
    age_labels = ['0-17', '18-64', '65+']
    variants = {i: [(i + 1) * 100 + group for group in (1, 2, 3)] for i in range(len(ASSESSMENTS))}
    write(folder, 'agegroup.csv', ['AGEGROUP_ID', 'LABEL'], enumerate(age_labels, 1))
    write(folder, 'gender.csv', ['GENDER_ID', 'LABEL'], [(1, 'MALE'), (2, 'FEMALE')])
    write(folder, 'assessment.csv', ['ASSESSMENT_ID', 'NAME'],
          [(i, name) for i, (name, _, _) in enumerate(ASSESSMENTS, 1)])
    write(folder, 'variant.csv', ['VARIANT_ID', 'NAME', 'ASSESSMENT_ID'],
          [(variant, '%s questionnaire %s' % (ASSESSMENTS[i][0], label), i + 1)
           for i, ids in variants.items() for variant, label in zip(ids, age_labels)])
    _write_variables(folder, rng, variants)
    _write_participants(folder, rng, variants)


def write_demo_data(emx2_folder):
    data = Path(emx2_folder) / 'data'
    if not data.is_dir():
        raise SystemExit('Not a molgenis-emx2 folder: %s' % emx2_folder)
    demo_folder = data / '_demodata' / 'applications' / 'lifelines'
    demo_folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as source:
        generate_source(source)
        for name, table in transform(Source(source)).items():
            folder = data / '_ontologies' if name in ONTOLOGIES else demo_folder
            table.to_csv(folder / ('%s.csv' % name), index=False, lineterminator='\n')


if __name__ == '__main__':
    write_demo_data(sys.argv[1])
