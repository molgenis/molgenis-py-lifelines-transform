import json
import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CONFIG_LOCATIONS = [PROJECT_DIR / 'config.json', PROJECT_DIR / '.config' / 'config.json']
VERSIONS = ['emx1', 'emx2']


class ConfigError(Exception):
    pass


@dataclass
class Config:
    # Configs from before EMX2 support have no version, and must keep working.
    version: str = 'emx1'
    molgenis_url: str = 'http://localhost:8080'
    molgenis_token: str = field(default='', repr=False)
    schema: str = 'Lifelines'
    orders_schema: str = 'LifelinesOrders'
    s3: dict = field(default_factory=dict, repr=False)
    catalog_folder: str = 'latest'
    src_dir: Path = PROJECT_DIR / 'catalog'
    target_dir: Path = PROJECT_DIR / 'generated'
    log_level: str = 'INFO'
    actions: dict = field(default_factory=dict)
    debug_mode: bool = False
    allow_missing_label: bool = False
    max_removed_fraction: float = 0.2
    upload_timeout_seconds: int = 7200

    def is_enabled(self, action):
        return self.actions.get(action, True)


def load_config(path=None):
    candidates = [Path(path)] if path else CONFIG_LOCATIONS
    found = next((candidate for candidate in candidates if candidate.is_file()), None)
    if not found:
        raise ConfigError('No config file found in: %s' % ', '.join(map(str, candidates)))

    raw = json.loads(found.read_text())
    molgenis = raw.get('molgenis', {})
    defaults = Config()
    version = molgenis.get('version', defaults.version)
    if version not in VERSIONS:
        raise ConfigError('molgenis.version is %r, expected one of: %s' % (version, ', '.join(VERSIONS)))
    return Config(
        version=version,
        molgenis_url=molgenis.get('hostname', defaults.molgenis_url).rstrip('/'),
        molgenis_token=os.environ.get('MOLGENIS_TOKEN') or molgenis.get('token', ''),
        schema=molgenis.get('schema', defaults.schema),
        orders_schema=molgenis.get('orders_schema', defaults.orders_schema),
        s3=raw.get('s3', {}),
        catalog_folder=raw.get('catalog_folder', defaults.catalog_folder),
        src_dir=PROJECT_DIR / raw.get('src_dir', 'catalog'),
        target_dir=PROJECT_DIR / raw.get('target_dir', 'generated'),
        log_level=raw.get('log_level', defaults.log_level),
        actions=raw.get('actions', {}),
        debug_mode=raw.get('debug_mode', defaults.debug_mode),
        allow_missing_label=raw.get('allow_missing_label', defaults.allow_missing_label),
        max_removed_fraction=raw.get('max_removed_fraction', defaults.max_removed_fraction),
        upload_timeout_seconds=raw.get('upload_timeout_seconds', defaults.upload_timeout_seconds),
    )
