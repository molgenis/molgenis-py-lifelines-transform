# Transform Lifelines

Loads the nightly Lifelines export into [MOLGENIS EMX2](https://github.com/molgenis/molgenis-emx2), as the backend of the
Lifelines webshop. For the EMX1 version, see release 0.48.2.

## Data model

The model is in `meta`, in the [EMX2 format](https://molgenis.github.io/molgenis-emx2/#/molgenis/use_schema).

| Schema            | Content                                              | Written by                  |
|-------------------|------------------------------------------------------|-----------------------------|
| `Lifelines`       | Variables, the variable tree, and participants (`Who`) | This script, every night  |
| `LifelinesOrders` | Orders                                               | The webshop, never the refresh |

Anonymous visitors have two roles in `Lifelines`:

- `CatalogueReader` reads all catalogue tables, but not `Who`.
- `Range` counts participants, rounded up to tens. Zero stays zero.

Do not give visitors `Count` or `Viewer`: these give exact counts, and `Viewer` also shows participants.

### Counts per variant

Visitors cannot use `Who_groupBy`. Request one count per variant, in one query:

```graphql
{
  v1: Who_agg(filter: { gender_group: { name: { equals: "Female" } }, variants: { id: { equals: 1 } } }) { count }
  v2: Who_agg(filter: { gender_group: { name: { equals: "Female" } }, variants: { id: { equals: 2 } } }) { count }
}
```

## Usage

Copy `config.json.example` to `config.json`. You can also set the token in the environment variable `MOLGENIS_TOKEN`.

```bash
python -m lifelines_transform.main setup    # Create the schemas, or update the model. Needs an admin token
python -m lifelines_transform.main refresh  # Load the newest data (default). Needs a manager token
```

`refresh` downloads the newest folder from s3, checks and transforms the files, and imports the result in one transaction.
Visitors see the old data until the import is complete. If a step fails, the old data stays and the exit code is 1.

`refresh` stops without an import if:

- a file or column is missing, or a file has no rows
- a key is not unique, or a reference points to an unknown row
- a table would lose more than `max_removed_fraction` of its rows

Set `allow_missing_label` to `true` to accept a `variable.csv` without `LABEL` column.

The participant id is replaced by a row number, and never sent to MOLGENIS.

## Development

```bash
python -m venv .venv
.venv/bin/pip install . pytest flake8
.venv/bin/pytest
.venv/bin/python tools/synthetic.py catalog/20260101_synthetic  # Made-up data at realistic volume
```

Set `actions.download` to `false` to load the newest folder in `catalog` instead of s3.
