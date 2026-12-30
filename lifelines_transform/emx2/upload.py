import logging
import time
import zipfile
from io import StringIO
from pathlib import Path

import pandas as pd
from molgenis_emx2_pyclient import Client

from lifelines_transform.config import PROJECT_DIR

log = logging.getLogger('transform')

TABLE_KEYS = {
    'Age group': ['name'],
    'Gender': ['name'],
    'Assessment': ['id'],
    'Variant': ['id'],
    'Section': ['name'],
    'Subsection': ['name'],
    'Variable': ['id'],
    'Variable enum': ['variable', 'code'],
    'Who': ['ll_nr'],
}
POLL_SECONDS = 2
MAX_UNREADABLE_POLLS = 10


class UploadError(Exception):
    pass


def connect(config):
    if not config.molgenis_token:
        raise UploadError('No MOLGENIS token. Set MOLGENIS_TOKEN, or molgenis.token in config.json')
    return Client(url=config.molgenis_url, token=config.molgenis_token)


def removed_rows(table_name, table, existing, max_removed_fraction):
    """Return the keys that are in MOLGENIS but no longer in the new data, marked for deletion."""
    keys = TABLE_KEYS[table_name]
    existing = existing[keys].astype(str)
    new = table[keys].astype(str)
    merged = existing.merge(new, on=keys, how='left', indicator=True)
    removed = merged.loc[merged['_merge'] == 'left_only', keys]
    if len(removed) > max_removed_fraction * len(existing):
        raise UploadError(
            '%s: the new data removes %d of %d rows. If this is correct, increase max_removed_fraction'
            % (table_name, len(removed), len(existing)))
    return removed.assign(mg_delete='true')


def _existing_keys(client, schema, table_name):
    keys = TABLE_KEYS[table_name]
    # Text, because pandas would turn a name such as '1a' or an empty value into something else.
    response = client.session.get('%s/%s/api/csv/%s' % (client.url, schema, table_name))
    response.raise_for_status()
    if not response.text.strip():
        return pd.DataFrame(columns=keys, dtype=str)
    return pd.read_csv(StringIO(response.text), dtype=str, keep_default_na=False, usecols=keys)


def write_zip(client, config, tables):
    """Write new, changed and removed rows to one zip, which MOLGENIS imports in one transaction."""
    config.target_dir.mkdir(parents=True, exist_ok=True)
    path = config.target_dir / 'lifelines.zip'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for table_name, table in tables.items():
            existing = _existing_keys(client, config.schema, table_name)
            removed = removed_rows(table_name, table, existing, config.max_removed_fraction)
            log.info('[upload] %s: %d rows, %d to remove', table_name, len(table), len(removed))
            if not removed.empty:
                table = pd.concat([table, removed])
            archive.writestr('%s.csv' % table_name, table.to_csv(index=False))
    return path


def upload_zip(client, schema, path, timeout_seconds):
    """Upload a zip and wait for the import.

    Does not use Client.upload_file: that polls without a pause, and never ends on other final states than
    COMPLETED and ERROR.
    """
    with open(path, 'rb') as file:
        response = client.session.post(
            '%s/%s/api/zip?async=true' % (client.url, schema), files={'file': file})
    if not response.ok:
        raise UploadError('Upload failed (%d): %s' % (response.status_code, response.text[:1000]))
    wait_for_task(client, response.json()['id'], timeout_seconds)
    log.info('[upload] import into %s completed', schema)


def wait_for_task(client, task_id, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    unreadable = 0
    while time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        # Through GraphQL, because /api/tasks is only for admins and a manager can do the refresh.
        response = client.session.post(client.api_graphql, json={
            'query': 'query($id: String) { _tasks(id: $id) { status description } }', 'variables': {'id': task_id}})
        task = _read_task(response)
        if task is None:
            # One failed poll does not mean that the import failed.
            unreadable += 1
            if unreadable >= MAX_UNREADABLE_POLLS:
                raise UploadError('Cannot read the status of import %s: %s' % (task_id, response.text[:500]))
            continue
        unreadable = 0
        if task['status'] == 'COMPLETED':
            return
        if task['status'] not in ('WAITING', 'RUNNING'):
            raise UploadError('Import ended as %s: %s' % (task['status'], task['description']))
    raise UploadError('Import %s did not finish within %d seconds' % (task_id, timeout_seconds))


def _read_task(response):
    try:
        return response.json()['data']['_tasks'][0]
    except (ValueError, KeyError, TypeError, IndexError):
        return None


async def setup_schemas(client, config):
    """Create the schemas if needed and apply the model, roles and members. Never touches data."""
    for schema, folder in ((config.schema, 'lifelines'), (config.orders_schema, 'lifelines_orders')):
        if schema not in client.schema_names:
            await client.create_schema(name=schema)
        path = _zip_folder(PROJECT_DIR / 'meta' / 'emx2' / folder, config.target_dir / ('%s_model.zip' % folder))
        upload_zip(client, schema, path, config.upload_timeout_seconds)


def _zip_folder(folder, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(Path(folder).glob('*.csv')):
            archive.write(file, file.name)
    return target
