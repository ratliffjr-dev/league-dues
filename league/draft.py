"""The draft: captains take turns picking from players who have paid enough to play."""

from flask import abort

from league.models import Draft, Pick, Team, User, db


def on_the_clock(order, number):
    """Whose turn is pick `number`? Snake order: 1-2-3-4, then 4-3-2-1, so nobody always picks last."""
    turn, slot = divmod(number - 1, len(order))
    return order[slot] if turn % 2 == 0 else order[-1 - slot]


def get(season, lock=False):
    query = Draft.query.filter_by(season=season)
    row = (query.with_for_update() if lock else query).first()
    return row or Draft(season=season, status="before", order=[], captains={})


def pool(season, draft, paid, need):
    """Approved players who have paid enough, aren't captains and haven't been picked."""
    taken = {p.user_id for p in Pick.query.filter_by(season=season)} | set(draft.captains.values())
    people = User.query.filter_by(approved=True).order_by(User.name)
    return [u for u in people if u.id not in taken and paid.get(u.id, 0) >= need]


def view(season, me, boss, paid, need):
    draft = get(season)
    names = {u.id: u.name for u in User.query}
    picks = Pick.query.filter_by(season=season).order_by(Pick.number).all()
    free = pool(season, draft, paid, need)
    number = len(picks) + 1
    clock = on_the_clock(draft.order, number) if draft.status == "live" and free else None
    captain = me.id in draft.captains.values()
    can_see = boss or captain
    return {
        "status": draft.status, "order": draft.order, "captains": draft.captains, "clock": clock, "number": number,
        "round": (number - 1) // len(draft.order) + 1 if draft.order else 1,
        "can_pick": bool(clock and (boss or draft.captains.get(str(clock)) == me.id)),
        "left": len(free),
        # Being missing from this list means you haven't paid, so only captains and the committee see it
        "pool": [{"id": u.id, "name": u.name, "guest": u.kind == "guest", "waiver": u.waiver_season == season}
                 for u in free] if can_see else [],
        "names": {str(i): names[i] for i in draft.captains.values()},
        "picks": [{"n": p.number, "team": p.team_id, "name": names[p.user_id]} for p in picks],
        "sides": {str(t.id): [names[u.id] for u in User.query.filter_by(team_id=t.id).order_by(User.name)]
                  for t in Team.query} if draft.status == "before" else {},
    }


def setup(season, rows, paid, need):
    """Save teams and captains. The order of the rows is the draft order."""
    draft = get(season, lock=True)
    if draft.status != "before":
        abort(409, "The draft has already started.")
    if not isinstance(rows, list) or not 2 <= len(rows) <= 12:
        abort(400, "A draft needs 2 to 12 teams.")
    order, captains = [], {}
    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name or len(name) > 60:
            abort(400, "Give every team a name, up to 60 letters.")
        team = db.session.get(Team, row["id"]) if row.get("id") else Team()
        if not team:
            abort(400, "That team doesn't exist.")
        team.name = name
        db.session.add(team)
        db.session.flush()
        order.append(team.id)
        if row.get("captain"):
            user = db.session.get(User, row["captain"])
            if not user or not user.approved or paid.get(user.id, 0) < need:
                abort(400, "Captains have to be paid up too.")
            captains[str(team.id)] = user.id
    if len(set(order)) != len(order) or len(set(captains.values())) != len(captains):
        abort(400, "Each team needs its own captain.")
    draft.order, draft.captains = order, captains
    db.session.add(draft)


def start(season):
    draft = get(season, lock=True)
    if draft.status != "before":
        abort(409, "The draft has already started.")
    if len(draft.order) < 2 or len(draft.captains) != len(draft.order):
        abort(400, "Pick a captain for every team first.")
    empty_teams(draft)
    draft.status = "live"


def empty_teams(draft):
    User.query.update({User.team_id: None})
    for team, uid in draft.captains.items():
        db.session.get(User, uid).team_id = int(team)


def pick(season, me, boss, uid, number, paid, need):
    # Locking the row makes two taps at the same moment go one after the other
    draft = get(season, lock=True)
    if draft.status != "live":
        abort(409, "The draft isn't open.")
    now = Pick.query.filter_by(season=season).count() + 1
    if number != now:
        abort(409, "Someone just picked. Check the board and try again.")
    team = on_the_clock(draft.order, now)
    if not boss and draft.captains[str(team)] != me.id:
        abort(403, "It's not your pick yet.")
    user = next((u for u in pool(season, draft, paid, need) if u.id == uid), None)
    if not user:
        abort(409, "That player isn't available.")
    db.session.add(Pick(season=season, number=now, team_id=team, user_id=uid))
    user.team_id = team


def undo(season):
    draft = get(season, lock=True)
    last = Pick.query.filter_by(season=season).order_by(Pick.number.desc()).first()
    if draft.status != "live" or not last:
        abort(409, "There's no pick to undo.")
    db.session.get(User, last.user_id).team_id = None
    db.session.delete(last)


def finish(season):
    draft = get(season, lock=True)
    if draft.status != "live":
        abort(409, "The draft isn't open.")
    draft.status = "done"


def reopen(season):
    """For players who paid after the draft ended. Picks carry on where they stopped."""
    draft = get(season, lock=True)
    if draft.status != "done":
        abort(409, "The draft isn't finished.")
    draft.status = "live"


def reset(season):
    draft = get(season, lock=True)
    if draft.status == "before":
        abort(409, "The draft hasn't started.")
    Pick.query.filter_by(season=season).delete()
    empty_teams(draft)
    draft.status = "before"
