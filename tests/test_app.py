import pytest

from league.models import SpendRequest, User, db


def me(r):
    return r.get_json()["me"]


def test_player_becomes_eligible_only_with_dues_and_waiver(post):
    r = post("view_as", {"role": "player"})
    assert me(r)["paid"] == 60 and not me(r)["eligible"]
    assert me(post("waiver", {"name": "Marcus Hale"}, uid=1))["eligible"]


def test_waiver_alone_is_not_enough(post, app):
    owes = User.query.filter_by(email="corey.vaughn@example.com").one()
    assert not me(post("waiver", {"name": "Corey"}, uid=owes.id))["eligible"]


@pytest.mark.parametrize("path, body", [
    ("cash", {"id": 1, "amount": 60}), ("approve", {"id": 3}), ("admit", {"id": 32}),
    ("request", {"title": "x", "category": "Other", "amount": 5}),
    ("score", {"id": 1, "hs": 1, "as": 2}), ("settings", {"goal": 1}),
])
def test_committee_actions_are_blocked_for_everyone_else(post, path, body):
    assert post(path, body).status_code == 401
    assert post(path, body, uid=1).status_code == 403


def test_players_cannot_see_the_roster_or_gift_amounts(post):
    r = post("view_as", {"role": "player"}).get_json()
    assert r["roster"] == [] and all("amount" not in d for d in r["donors"])


def test_visitors_cannot_see_purchases(app):
    r = app.test_client().get("/api/state").get_json()
    assert r["requests"] == [] and r["me"] is None


def test_purchase_needs_two_other_people(post):
    # Request 4 was made by user 11 and has no approvals yet
    assert post("approve", {"id": 4}, uid=11).status_code == 403
    assert post("approve", {"id": 4}, uid=2).status_code == 200
    assert post("approve", {"id": 4}, uid=2).status_code == 409
    assert db.session.get(SpendRequest, 4).status == "pending"
    post("approve", {"id": 4}, uid=5)
    db.session.expire_all()
    assert db.session.get(SpendRequest, 4).status == "approved"


def test_cash_counts_toward_dues(post):
    before = post("view_as", {"role": "committee"}).get_json()["dues"]
    assert post("cash", {"id": 7, "amount": 45}, uid=2).get_json()["dues"] == before + 45


@pytest.mark.parametrize("amount", [0, 4, -20, 5001, 10.5, "50", None, True])
def test_bad_donation_amounts_are_refused(post, amount):
    assert post("donate", {"amount": amount, "name": "A"}).status_code == 400


def test_members_cannot_buy_the_guest_plan(post):
    assert post("dues", {"plan": "guest"}, uid=1).status_code == 400


def test_new_accounts_wait_for_approval(post):
    r = post("signup", {"name": "New Guy", "email": "New@example.com", "password": "long enough pw"})
    assert r.status_code == 200 and not me(r)["approved"]
    uid = me(r)["id"]
    assert post("dues", {"plan": "monthly15"}, uid=uid).status_code == 403
    assert post("login", {"email": "new@example.com", "password": "wrong password"}).status_code == 401
    assert post("login", {"email": "new@example.com", "password": "long enough pw"}).status_code == 200
    assert post("signup", {"name": "Copy", "email": "new@example.com", "password": "long enough pw"}).status_code == 409


def test_demo_accounts_have_no_password(post):
    assert post("login", {"email": "devin.cole@example.com", "password": "!"}).status_code == 401


def test_requests_from_other_sites_are_refused(app):
    assert app.test_client().post("/api/logout", json={}).status_code == 400


def test_roster_csv(app):
    client = app.test_client()
    assert client.get("/api/roster.csv").status_code == 401
    with client.session_transaction() as s:
        s["uid"] = 2
    assert "Marcus Hale" in client.get("/api/roster.csv").text


def test_health(app):
    assert app.test_client().get("/readyz").status_code == 200
