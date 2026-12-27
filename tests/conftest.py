import os

import pytest

# Always test the public settings, never your private ones
os.environ.update(DEMO_MODE="false", SECRET_KEY="test", LEAGUE_CONFIG="")
from league import app as league_app
from league.models import db


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setattr(league_app.limiter, "enabled", False)
    app = league_app.create_app(os.getenv("TEST_DATABASE_URL", "sqlite://"))
    with app.app_context():
        db.drop_all()
        db.create_all()
        league_app.load_seed()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def post(app):
    """post(path, body, uid) acts as that user. 1 is a player, 2 and 11 are on the committee."""

    def send(path, body=None, uid=None):
        client = app.test_client()
        if uid:
            with client.session_transaction() as s:
                s["uid"] = uid
        return client.post("/api/" + path, json=body or {}, headers={"X-League": "1"})

    return send
