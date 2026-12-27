import pytest

from league.draft import on_the_clock
from league.models import Pick, User, db

BOSS, PLAYER, BLITZ_CAPTAIN, RED_ZONE_CAPTAIN = 2, 1, 9, 3


@pytest.fixture
def live(post):
    d = post("view_as", {"role": "committee"}).get_json()
    teams = {t["id"]: t["name"] for t in d["teams"]}
    rows = [{"id": i, "name": teams[i], "captain": d["draft"]["captains"][str(i)]} for i in d["draft"]["order"]]
    r = post("draft", {"step": "start", "teams": rows}, uid=BOSS)
    assert r.status_code == 200
    return r.get_json()["draft"]


def test_snake_order():
    assert [on_the_clock([1, 2, 3], n) for n in range(1, 10)] == [1, 2, 3, 3, 2, 1, 1, 2, 3]


def test_pool_is_only_players_who_paid(live, post):
    ids = {p["id"] for p in live["pool"]}
    roster = post("view_as", {"role": "committee"}).get_json()["roster"]
    captains = set(live["captains"].values())
    assert ids == {p["id"] for p in roster if p["approved"] and p["paid"] >= 60} - captains


def test_paying_puts_you_in_the_pool(live, post):
    assert 7 not in {p["id"] for p in live["pool"]}
    r = post("cash", {"id": 7, "amount": 45}, uid=BOSS).get_json()
    assert 7 in {p["id"] for p in r["draft"]["pool"]}


def test_only_the_captain_on_the_clock_can_pick(live, post):
    body = {"id": live["pool"][0]["id"], "number": 1}
    assert post("pick", body).status_code == 401
    assert post("pick", body, uid=PLAYER).status_code == 403
    assert post("pick", body, uid=RED_ZONE_CAPTAIN).status_code == 403
    r = post("pick", body, uid=BLITZ_CAPTAIN)
    assert r.status_code == 200 and r.get_json()["draft"]["clock"] == 3
    assert db.session.get(User, body["id"]).team_id == 1


def test_a_double_tap_or_taken_player_is_refused(live, post):
    first, second = live["pool"][0]["id"], live["pool"][1]["id"]
    assert post("pick", {"id": first, "number": 1}, uid=BOSS).status_code == 200
    assert post("pick", {"id": second, "number": 1}, uid=BOSS).status_code == 409
    assert post("pick", {"id": first, "number": 2}, uid=BOSS).status_code == 409
    assert Pick.query.count() == 1


def test_unpaid_players_cannot_be_drafted(live, post):
    assert post("pick", {"id": 7, "number": 1}, uid=BOSS).status_code == 409


def test_whole_draft_then_late_player(live, post):
    d = live
    while d["clock"]:
        d = post("pick", {"id": d["pool"][0]["id"], "number": d["number"]}, uid=BOSS).get_json()["draft"]
    sizes = [sum(p["team"] == t for p in d["picks"]) for t in d["order"]]
    assert sum(sizes) == len(live["pool"]) and max(sizes) - min(sizes) <= 1
    assert post("draft", {"step": "finish"}, uid=BOSS).get_json()["draft"]["status"] == "done"
    post("cash", {"id": 7, "amount": 45}, uid=BOSS)
    d = post("draft", {"step": "reopen"}, uid=BOSS).get_json()["draft"]
    assert [p["id"] for p in d["pool"]] == [7]


def test_undo_and_start_over(live, post):
    uid = live["pool"][0]["id"]
    post("pick", {"id": uid, "number": 1}, uid=BOSS)
    d = post("draft", {"step": "undo"}, uid=BOSS).get_json()["draft"]
    assert d["number"] == 1 and uid in {p["id"] for p in d["pool"]}
    assert post("draft", {"step": "undo"}, uid=BOSS).status_code == 409
    assert post("draft", {"step": "reset"}, uid=BOSS).get_json()["draft"]["status"] == "before"


def test_setup_rules(post):
    def save(rows, uid=BOSS):
        return post("draft", {"step": "save", "teams": rows}, uid=uid).status_code

    good = [{"id": 1, "name": "A", "captain": 9}, {"id": 0, "name": "Brand new", "captain": 3}]
    assert save(good, uid=PLAYER) == 403
    assert save(good) == 200
    assert save([good[0], {"id": 2, "name": "B", "captain": 9}]) == 400  # same captain twice
    assert save([good[0], {"id": 2, "name": "B", "captain": 7}]) == 400  # hasn't paid
    assert save(good[:1]) == 400
    assert post("draft", {"step": "start", "teams": [good[0], {"id": 2, "name": "B"}]}, uid=BOSS).status_code == 400


def test_players_cannot_see_who_is_in_the_pool(live, post):
    d = post("view_as", {"role": "player"}).get_json()["draft"]
    assert d["pool"] == [] and d["left"] == len(live["pool"])
