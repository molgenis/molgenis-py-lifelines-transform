# Transform Lifelines

Loads the nightly Lifelines export into MOLGENIS, as the backend of the Lifelines webshop. Supports both MOLGENIS EMX1 and
[MOLGENIS EMX2](https://github.com/molgenis/molgenis-emx2).

## Choose EMX1 or EMX2

Set `molgenis.version` in `config.json` to `emx1` or `emx2`. Without this setting the target is `emx1`, so that configs from
before EMX2 support keep working. One run loads one target: to fill both, run the script twice, each with its own config.

| Setting                                                       | EMX1 | EMX2 |
|---------------------------------------------------------------|------|------|
| `actions.download`, `actions.upload`                          | yes  | yes  |
| `actions.transform`: `false` uploads the existing tsv files   | yes  |      |
| `debug_mode`: skip malformed lines, and never upload          | yes  |      |
| `molgenis.schema`, `molgenis.orders_schema`                   |      | yes  |
| `allow_missing_label`, `max_removed_fraction`, `upload_timeout_seconds` | | yes |

## Usage

Copy `config.json.example` to `config.json`. You can also set the token in the environment variable `MOLGENIS_TOKEN`.

```bash
python -m lifelines_transform.main refresh  # Load the newest data (default)
python -m lifelines_transform.main setup    # EMX2 only: create the schemas, or update the model
python -m lifelines_transform.main --config other.json  # Use another config file
```

`refresh` downloads the newest folder from s3, transforms the files, and imports the result. If a step fails, the exit code
is 1.

## EMX1

The model is in `meta/emx1/attributes.tsv`. `refresh` deletes the old `lifelines` tables, imports the new ones, and sets the
permissions of anonymous visitors and the indexing depth. It does not touch the *order* and *catalog_users* tables.

The old data is deleted before the import: if the import fails, the catalogue stays empty until the next successful run.

## EMX2

### Data model

The model is in `meta/emx2`, in the [EMX2 format](https://molgenis.github.io/molgenis-emx2/#/molgenis/use_schema).

| Schema            | Content                                              | Written by                  |
|-------------------|------------------------------------------------------|-----------------------------|
| `Lifelines`       | Variables, the variable tree, and participants (`Who`) | This script, every night  |
| `LifelinesOrders` | Orders                                               | The webshop, never the refresh |

Anonymous visitors have two roles in `Lifelines`:

- `CatalogueReader` reads all catalogue tables, but not `Who`.
- `Range` counts participants, rounded up to tens. Zero stays zero.

Do not give visitors `Count` or `Viewer`: these give exact counts, and `Viewer` also shows participants.

#### Counts per variant

Visitors cannot use `Who_groupBy`. Request one count per variant, in one query:

```graphql
{
  v1: Who_agg(filter: { gender_group: { name: { equals: "Female" } }, variants: { id: { equals: 1 } } }) { count }
  v2: Who_agg(filter: { gender_group: { name: { equals: "Female" } }, variants: { id: { equals: 2 } } }) { count }
}
```

### Setup and refresh

`setup` needs an admin token, `refresh` a manager token.

`refresh` imports everything in one transaction. Visitors see the old data until the import is complete. If a step fails,
the old data stays.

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

`docker-compose.yml` describes a local EMX1 stack.

## Kubernetes

There are 2 Kubernetes namespaces: **lifelines-catalog-test**, **lifelines-catalog-accept**

    # Show all running services/pods:
    kubectl get pods --namespace lifelines-catalog-test

    # Show all cronjobs:
    kubectl get cronjobs --namespace lifelines-catalog-test

    # Create a manual job to trigger the lifelines-transform script:
    kubectl create job manual-transform --from cronjob/transform --namespace lifelines-catalog-test

    # Delete it afterwards
    kubectl delete job manual-transform --namespace lifelines-catalog-test

    # Info about the manual-transform job
    kubectl describe job manual-transform --namespace lifelines-catalog-test

    # Show the log from the manual cronjob pod:
    kubectl logs manual-transform-bs7lx --namespace lifelines-catalog-test

    # Create a Kubernetes secret:
    kubectl create secret generic transform-config --from-file=config.json --namespace lifelines-catalog-test

A [Kubernetes cronjob](https://rancher.molgenis.org:7777/p/c-rrz2w:p-dtpjq/workload/cronjob:lifelines-catalog-test:transform)
is setup to run the transform in a container every night.

### Mirror to Minio server

To test the whole transfrom flow, spin up a Minio client(`minio/mc`) on the cluster.
Open a shell to the pod and fill in *accessKey* and *secretKey* from the Vault and mirror:

    # vi ~/.mc/config.json

    "version": "9",
    "hosts": {
        "molgenis": {
            "url": "http://backend-lifelines-minio.backend-lifelines.svc:9000",
            "accessKey": "molgenis",
            "secretKey": "molgenis",
            "api": "S3v4",
            "lookup": "auto"
        },
        "s3": {
            "url": "https://s3.eu-central-1.amazonaws.com",
            "accessKey": "",
            "secretKey": "",
            "api": "S3v4",
            "region": "eu-central-1",
            "lookup": "dns"
        }
    }

    mc mirror s3/ll-catalogue-a molgenis/fleur

Mirror Lifelines data to the Lifelines Minio service and port-forward the service
to your local machine. The same can be done with the Molgenis backend:

    kubectl port-forward svc/dev-lifelines-molgenis 8080:8080 --namespace dev-lifelines
    kubectl port-forward svc/backend-lifelines-minio 9000:9000 --namespace backend-lifelines
