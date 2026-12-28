import logging

from minio import Minio

log = logging.getLogger('transform')


def download_catalog(config):
    """Download one catalog folder from s3 and return the local path."""
    s3 = config.s3
    bucket = s3['bucket']
    log.info('[download] host: %s, bucket: %s', s3['hostname'], bucket)
    client = Minio(
        s3['hostname'],
        access_key=s3['accessKey'],
        secret_key=s3['secretKey'],
        secure=s3['secure'],
        region=s3['region'],
    )

    folder = config.catalog_folder
    if folder == 'latest':
        # Folder names start with a timestamp, so the last one is the newest.
        folders = sorted(item.object_name for item in client.list_objects(bucket) if item.is_dir)
        if not folders:
            raise FileNotFoundError('No catalog folders found in bucket %s' % bucket)
        folder = folders[-1]
    folder = folder.rstrip('/')

    log.info('[download] catalog folder: %s', folder)
    for item in client.list_objects(bucket, prefix=folder + '/', recursive=True):
        log.info(' - %s', item.object_name)
        client.fget_object(bucket, item.object_name, str(config.src_dir / item.object_name))
    return config.src_dir / folder


def select_local_catalog(config):
    if config.catalog_folder != 'latest':
        return config.src_dir / config.catalog_folder
    folders = sorted(path for path in config.src_dir.iterdir() if path.is_dir())
    if not folders:
        raise FileNotFoundError('No catalog folders found in %s' % config.src_dir)
    return folders[-1]
