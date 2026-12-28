"""Generate made-up source files with the layout and volume of the Lifelines export.

Usage: python tools/synthetic.py <target folder> [scale]
"""
import csv
import random
import sys
from pathlib import Path

ASSESSMENTS = ['1a', '1b', '1c', '2a', '2b', 'sec', 'covq', '3a', 'bluq', 'shiq']
# Share of participants per assessment: 1a and 2a are large, the additional ones small.
PARTICIPATION = [0.99, 0.75, 0.6, 0.72, 0.6, 0.05, 0.4, 0.2, 0.004, 0.02]
VARIANTS, VARIABLES, PARTICIPANTS, SUBSECTIONS = 250, 22400, 169720, 228


def write(folder, name, header, rows):
    with open(folder / name, 'w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file, quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerows(rows)


def generate(folder, scale=1.0, seed=1):
    rng = random.Random(seed)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    variables, participants = int(VARIABLES * scale), int(PARTICIPANTS * scale)

    write(folder, 'agegroup.csv', ['AGEGROUP_ID', 'LABEL'], [(1, '0-17'), (2, '18-64'), (3, '65+')])
    write(folder, 'gender.csv', ['GENDER_ID', 'LABEL'], [(1, 'MALE'), (2, 'FEMALE')])
    write(folder, 'assessment.csv', ['ASSESSMENT_ID', 'NAME'],
          [(100 + i, name) for i, name in enumerate(ASSESSMENTS)])
    by_assessment = {i: [] for i in range(len(ASSESSMENTS))}
    for variant in range(VARIANTS):
        by_assessment[variant % len(ASSESSMENTS)].append(1000 + variant)
    write(folder, 'variant.csv', ['VARIANT_ID', 'NAME', 'ASSESSMENT_ID'],
          [(v, '%s_variant_%d' % (ASSESSMENTS[a], v), 100 + a) for a, ids in by_assessment.items() for v in ids])

    subsections = ['Values, beliefs, priorities'] + ['Subsection %03d' % i for i in range(1, SUBSECTIONS)]
    location = [('Section %02d' % (i % 12), name) for i, name in enumerate(subsections)]
    variable_rows, enum_rows, what_when = [], [], []
    for i in range(variables):
        # A parent can come after its subvariables in the file, as in the real export.
        parent = 1 + (i // 10) * 10 + 9 if i % 10 in (1, 2, 3, 4, 5) and (i // 10) * 10 + 9 < variables else ''
        section, subsection = location[i % SUBSECTIONS]
        alternative = location[(i * 7 + 3) % SUBSECTIONS] if i % 5 < 2 else ('', '')
        wiki = 'https://wiki.example.org/%d' % (i % SUBSECTIONS) if i % SUBSECTIONS < 77 else ''
        variable_rows.append((i + 1, 'VAR_%05d' % i, 'Label of variable %d' % i, parent,
                              'English "definition", number %d' % i, 'Nederlandse definitie %d' % i,
                              section, subsection, *alternative, wiki))
        enum_rows += [(i + 1, code, 'optie %d' % code, 'option %d' % code)
                      for code in range(1, 1 + rng.choice([0, 2, 5, 3]))]
        what_when += [(i + 1, v) for v in rng.sample(range(1000, 1000 + VARIANTS), rng.choice([0, 1, 2, 4, 6]))]
    write(folder, 'variable.csv', [
        'VARIABLE_ID', 'VARIABLE_NAME', 'LABEL', 'SUBVARIABLE_OF', 'DEFINITION_EN', 'DEFINITION_NL', 'SECTION_NAME',
        'SUBSECTION_NAME', 'ALT_SECTION_NAME', 'ALT_SUBSECTION_NAME', 'WIKI_HYPERLINK'], variable_rows)
    write(folder, 'variable-enumeration.csv',
          ['VARIABLE_ID', 'ENUMERATION_CODE', 'ENUMERATION_NL', 'ENUMERATION_EN'], enum_rows)
    write(folder, 'whatwhen.csv', ['VARIABLE_ID', 'VARIANT_ID'], what_when)

    who, who_when = [], []
    for i in range(participants):
        participant = 900000000 + i * 13
        ages = [rng.choices(['1', '2', '3', ''], weights)[0]
                for weights in ([9, 82, 8, 1], [5, 58, 9, 28], [1, 15, 4, 80])]
        who.append((participant, rng.choice('12'), *ages, rng.randint(1920, 2015),
                    *[str(rng.random() < share).lower() for share in (0.06, 0.01, 0.09, 0.21)]))
        for assessment, share in enumerate(PARTICIPATION):
            if rng.random() < share:
                who_when += [(participant, v) for v in rng.sample(by_assessment[assessment], 2)]
    write(folder, 'who.csv', [
        'PARTICIPANT_ID', 'GENDER', 'AGE_GROUP_AT1A', 'AGE_GROUP_AT2A', 'AGE_GROUP_AT3A', 'DATE_OF_BIRTH',
        'SUBCOHORTDAG3', 'SUBCOHORTDEEP', 'SUBCOHORTGWAS', 'SUBCOHORTUGLI'], who)
    write(folder, 'whowhen.csv', ['PARTICIPANT_ID', 'VARIANT_ID'], who_when)


if __name__ == '__main__':
    generate(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 1.0)
