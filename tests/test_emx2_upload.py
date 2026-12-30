from json import dumps, loads
from types import SimpleNamespace

import pytest

from lifelines_transform.emx2 import upload
from lifelines_transform.config import Config


def client_with(*bodies):
    responses = iter(bodies)

    def post(url, json):
        text = next(responses)
        return SimpleNamespace(text=text, json=lambda: loads(text))
    return SimpleNamespace(api_graphql='http://test', session=SimpleNamespace(post=post))


def task(status, description=''):
    return dumps({'data': {'_tasks': [{'status': status, 'description': description}]}})


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(upload, 'POLL_SECONDS', 0)


def test_continues_after_an_unreadable_status():
    upload.wait_for_task(client_with('{"errors": []}', 'no json', task('RUNNING'), task('COMPLETED')),
                         '1', 5)


def test_failed_import_shows_the_reason():
    with pytest.raises(upload.UploadError, match='ERROR: key not present'):
        upload.wait_for_task(client_with(task('ERROR', 'key not present')), '1', 5)


def test_stops_when_status_stays_unreadable():
    with pytest.raises(upload.UploadError, match='Cannot read the status'):
        upload.wait_for_task(client_with(*['{"errors": []}'] * upload.MAX_UNREADABLE_POLLS), '1', 5)


def test_missing_token_is_reported_before_connecting():
    with pytest.raises(upload.UploadError, match='No MOLGENIS token'):
        upload.connect(Config())
