import argparse
import asyncio
import logging
import sys
import time

from lifelines_transform import __version__
from lifelines_transform.config import ConfigError, load_config
from lifelines_transform.download import download_catalog, select_local_catalog
from lifelines_transform.emx1.transform import Transform
from lifelines_transform.emx1.upload import Upload
from lifelines_transform.emx2 import upload as emx2_upload
from lifelines_transform.emx2.transform import Source, transform

log = logging.getLogger('transform')


def configure_logging(level):
    formatter = logging.Formatter('%(asctime)s.%(msecs)03dZ [%(levelname)s] %(message)s', '%Y-%m-%dT%H:%M:%S')
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    log.handlers = [handler]
    log.setLevel(level)


def setup(config):
    if config.version != 'emx2':
        raise ConfigError('setup is only for EMX2. In EMX1, refresh also creates the data model')
    with emx2_upload.connect(config) as client:
        asyncio.run(emx2_upload.setup_schemas(client, config))


def refresh(config):
    folder = download_catalog(config) if config.is_enabled('download') else select_local_catalog(config)
    log.info('catalog folder: %s', folder)
    {'emx1': refresh_emx1, 'emx2': refresh_emx2}[config.version](config, folder)


def refresh_emx1(config, folder):
    if config.is_enabled('transform'):
        Transform(config, folder).transform_data()
    if not config.is_enabled('upload'):
        log.info('upload is disabled')
        return
    if config.debug_mode:
        # Debug mode skips malformed lines. Do not upload potentially incomplete data.
        log.warning('upload is not allowed in debug mode')
        return
    upload = Upload(config)
    upload.delete_molgenis_entities()
    upload.zip_transformed_data()
    upload.upload_transformed_data_zip()
    upload.set_entities_permissions()
    upload.set_entity_indexing_depth('lifelines_subsection_variable')


def refresh_emx2(config, folder):
    tables = transform(Source(folder, config.allow_missing_label))
    if not config.is_enabled('upload'):
        log.info('upload is disabled')
        return
    with emx2_upload.connect(config) as client:
        path = emx2_upload.write_zip(client, config, tables)
        emx2_upload.upload_zip(client, config.schema, path, config.upload_timeout_seconds)


def main(arguments=None):
    parser = argparse.ArgumentParser(description='Load the Lifelines catalogue into MOLGENIS EMX1 or EMX2')
    parser.add_argument('command', nargs='?', choices=['refresh', 'setup'], default='refresh',
                        help='refresh: load the newest data (default). '
                             'setup: create or update the data model (EMX2 only)')
    parser.add_argument('--config', help='path of config.json')
    options = parser.parse_args(arguments)

    configure_logging(logging.INFO)
    start = time.monotonic()
    try:
        config = load_config(options.config)
        log.setLevel(config.log_level)
        log.info('version %s, command: %s, target: %s', __version__, options.command, config.version)
        {'refresh': refresh, 'setup': setup}[options.command](config)
    except Exception as error:
        log.error('%s: %s', type(error).__name__, error)
        log.debug('details', exc_info=True)
        return 1
    log.info('finished in %.0f seconds', time.monotonic() - start)
    return 0


if __name__ == '__main__':
    sys.exit(main())
