import argparse
import asyncio
import logging
import sys
import time

from lifelines_transform import __version__
from lifelines_transform.config import load_config
from lifelines_transform.download import download_catalog, select_local_catalog
from lifelines_transform.transform import Source, transform
from lifelines_transform.upload import connect, setup_schemas, upload_zip, write_zip

log = logging.getLogger('transform')


def configure_logging(level):
    formatter = logging.Formatter('%(asctime)s.%(msecs)03dZ [%(levelname)s] %(message)s', '%Y-%m-%dT%H:%M:%S')
    formatter.converter = time.gmtime
    handler = logging.StreamHandler()
    handler.setFormatter(formatter)
    log.handlers = [handler]
    log.setLevel(level)


def setup(config):
    with connect(config) as client:
        asyncio.run(setup_schemas(client, config))


def refresh(config):
    folder = download_catalog(config) if config.is_enabled('download') else select_local_catalog(config)
    log.info('catalog folder: %s', folder)
    tables = transform(Source(folder, config.allow_missing_label))
    if not config.is_enabled('upload'):
        log.info('upload is disabled')
        return
    with connect(config) as client:
        path = write_zip(client, config, tables)
        upload_zip(client, config.schema, path, config.upload_timeout_seconds)


def main(arguments=None):
    parser = argparse.ArgumentParser(description='Load the Lifelines catalogue into MOLGENIS EMX2')
    parser.add_argument('command', nargs='?', choices=['refresh', 'setup'], default='refresh',
                        help='refresh: load the newest data (default). setup: create or update the data model')
    parser.add_argument('--config', help='path of config.json')
    options = parser.parse_args(arguments)

    configure_logging(logging.INFO)
    start = time.monotonic()
    try:
        config = load_config(options.config)
        log.setLevel(config.log_level)
        log.info('version %s, command: %s', __version__, options.command)
        {'refresh': refresh, 'setup': setup}[options.command](config)
    except Exception as error:
        log.error('%s: %s', type(error).__name__, error)
        log.debug('details', exc_info=True)
        return 1
    log.info('finished in %.0f seconds', time.monotonic() - start)
    return 0


if __name__ == '__main__':
    sys.exit(main())
