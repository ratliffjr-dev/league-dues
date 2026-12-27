import csv
import io
import json
import os
import pathlib

import click
from flask import Flask, Response, abort, current_app, jsonify, request, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from league import draft, payments
from league.models import Approval, Draft, Game, Payment, Setting, SpendRequest, Team, User, db, now

ROOT = pathlib.Path(__file__).parent
PLACEHOLDER = "change-this"


def load_config():
    """Public settings from the repo, with your league's own on top if private/config.json exists."""
    config = json.loads((ROOT / "config.json").read_text())
    private = os.getenv("LEAGUE_CONFIG", str(ROOT.parent / "private" / "config.json"))
    if private and pathlib.Path(private).is_file():
        config.update(json.loads(pathlib.Path(private).read_text()))
    return config


CFG = load_config()
SEASON = CFG["season"]
limiter = Limiter(get_remote_address)
DUMMY_HASH = generate_password_hash("not a real password")


def setting(key):
    row = db.session.get(Setting, key)
    return row.value if row else CFG[key]


def current_user():
    uid = session.get("uid")
    return db.session.get(User, uid) if uid else None


def member():
    user = current_user()
    if not user:
        abort(401, "Sign in first.")
    if not user.approved:
        abort(403, "The committee still has to approve your account.")
    return user


def committee():
    user = member()
    if user.role != "committee":
        abort(403, "Only the committee can do that.")
    return user


def text(body, key, limit, required=True):
    value = str(body.get(key) or "").strip()
    if required and not value:
        abort(400, f"Fill in {key}.")
    if len(value) > limit:
        abort(400, f"Keep {key} under {limit} characters.")
    return value


def whole(body, key, low, high):
    value = body.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        abort(400, f"{key.capitalize()} must be a whole number from {low} to {high}.")
    return value


def dues_paid():
    rows = db.session.query(Payment.user_id, func.sum(Payment.cents)).filter_by(season=SEASON, kind="dues")
    return {uid: int(total) for uid, total in rows.group_by(Payment.user_id)}


def person(user, paid):
    dollars = paid.get(user.id, 0) / 100
    waiver = user.waiver_season == SEASON
    return {
        "id": user.id, "name": user.name, "role": user.role, "kind": user.kind, "approved": user.approved,
        "team": user.team_id, "paid": dollars, "waiver": waiver,
        "eligible": bool(user.approved and waiver and dollars >= setting("eligible")),
    }


def state():
    me = current_user()
    inside = bool(me and me.approved)
    boss = inside and me.role == "committee"
    paid = dues_paid()
    gifts = Payment.query.filter_by(season=SEASON, kind="donation").order_by(Payment.id.desc()).all()
    spends = SpendRequest.query.filter_by(season=SEASON).order_by(SpendRequest.id).all()
    out = {
        "demo": DEMO(), "card": current_app.config["STRIPE_READY"], "me": person(me, paid) if me else None,
        "settings": {**{k: CFG[k] for k in ("league", "season", "waiver", "member_label", "give_back", "supporters")},
                     **{k: setting(k) for k in ("goal", "eligible", "approvals")}},
        "plans": CFG["plans"],
        "dues": sum(paid.values()) / 100, "donated": sum(p.cents for p in gifts) / 100,
        "spent": sum(r.cents for r in spends if r.status == "approved") / 100,
        # Names and notes are public. What each person gave is for the committee only.
        "donors": [{"name": p.donor, "note": p.note, **({"amount": p.cents / 100} if boss else {})} for p in gifts],
        "teams": [{"id": t.id, "name": t.name} for t in Team.query.order_by(Team.id)],
        "games": [{"id": g.id, "week": g.week, "home": g.home_id, "away": g.away_id, "hs": g.home_score,
                   "as": g.away_score} for g in Game.query.filter_by(season=SEASON).order_by(Game.week, Game.id)],
        "requests": [], "roster": [], "draft": None,
    }
    if inside:
        out["draft"] = draft.view(SEASON, me, boss, dues_paid(), setting("eligible") * 100)
        out["requests"] = [{
            "id": r.id, "title": r.title, "category": r.category, "vendor": r.vendor, "amount": r.cents / 100,
            "status": r.status, "by": r.user.name, "approvals": [a.user.name for a in r.approvals],
            "can_approve": boss and r.status == "pending" and r.user_id != me.id
            and me.id not in [a.user_id for a in r.approvals],
        } for r in spends]
    if boss:
        out["roster"] = [person(u, paid) for u in User.query.order_by(User.name)]
    return out


def DEMO():
    return os.getenv("DEMO_MODE") == "true"


def engine_options(url):
    options = {"pool_pre_ping": True}
    if url.startswith("mysql"):
        # After waiting for a locked row, see what the other person just saved, not an old copy
        options["isolation_level"] = "READ COMMITTED"
    return options


def create_app(database=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY") or ("demo-only" if DEMO() else None),
        SQLALCHEMY_DATABASE_URI=database or os.getenv("DATABASE_URL", "sqlite:///league.db"),
        SQLALCHEMY_ENGINE_OPTIONS=engine_options(database or os.getenv("DATABASE_URL", "")),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("PUBLIC_URL", "").startswith("https"),
        MAX_CONTENT_LENGTH=256 * 1024, RATELIMIT_STORAGE_URI="memory://",
    )
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY (or DEMO_MODE=true to try it out).")
    if not DEMO() and app.config["SECRET_KEY"].startswith(PLACEHOLDER):
        raise RuntimeError("SECRET_KEY is still the example value. Make your own before real people sign in.")
    db.init_app(app)
    limiter.init_app(app)
    payments.configure(app)
    if DEMO() and app.config["STRIPE_READY"] and os.getenv("ALLOW_LIVE_PAYMENTS") == "true":
        raise RuntimeError("Demo mode lets anyone in, so it can't run with live payments.")
    app.register_blueprint(payments.bp)

    @app.before_request
    def same_site_only():
        # Browsers won't let another website add this header, so a forged form can't act as you.
        if request.method == "POST" and request.path.startswith("/api/") and request.headers.get("X-League") != "1":
            abort(400, "Missing header.")

    @app.after_request
    def headers(r):
        r.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'")
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.errorhandler(HTTPException)
    def as_json(e):
        return jsonify(error=e.description), e.code

    @app.errorhandler(IntegrityError)
    def already_there(e):
        db.session.rollback()
        return jsonify(error="Someone just did that. Refresh and try again."), 409

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/healthz")
    def healthz():
        return jsonify(status="ok")

    @app.get("/readyz")
    def readyz():
        db.session.execute(db.text("SELECT 1"))
        return jsonify(status="ready")

    @app.get("/api/state")
    def get_state():
        return jsonify(state())

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Bad request.")
        return data

    # Accounts

    @app.post("/api/signup")
    @limiter.limit("10/hour")
    def signup():
        b = body()
        name, email = text(b, "name", 80), text(b, "email", 190).lower()
        password = str(b.get("password") or "")
        if "@" not in email:
            abort(400, "That email doesn't look right.")
        if not 10 <= len(password) <= 200:
            abort(400, "Use a password of at least 10 characters.")
        kind = "guest" if b.get("kind") == "guest" else "member"
        user = User(name=name, email=email, kind=kind, password_hash=generate_password_hash(password))
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            abort(409, "That email already has an account. Sign in instead.")
        session.clear()
        session["uid"] = user.id
        return jsonify(state())

    @app.post("/api/login")
    @limiter.limit("10/minute")
    def login():
        b = body()
        user = User.query.filter_by(email=str(b.get("email") or "").strip().lower()).first()
        known = user is not None and user.password_hash != "!"
        ok = check_password_hash(user.password_hash if known else DUMMY_HASH, str(b.get("password") or ""))
        if not (known and ok):
            abort(401, "Wrong email or password.")
        session.clear()
        session["uid"] = user.id
        return jsonify(state())

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify(state())

    @app.post("/api/view_as")
    def view_as():
        if not DEMO():
            abort(404)
        session["uid"] = {"committee": 2, "captain": 9}.get(body().get("role"), 1)
        return jsonify(state())

    # Money in

    def take(label, dollars, meta, monthly=False, **row):
        """Send the payer to Stripe, or in the demo just write it down."""
        if app.config["STRIPE_READY"]:
            user = current_user()
            meta = {**meta, "season": SEASON}
            url = payments.checkout(label, dollars * 100, meta, monthly, user.email if user else None)
            return jsonify(url=url)
        if not DEMO():
            abort(503, "Card payments aren't set up yet.")
        payments.record(SEASON, meta["kind"], dollars * 100, "demo", **row)
        return jsonify(state())

    @app.post("/api/donate")
    @limiter.limit("20/hour", exempt_when=DEMO)
    def donate():
        b = body()
        amount = whole(b, "amount", 5, 5000)
        donor = "Anonymous" if b.get("anonymous") else text(b, "name", 80)
        note = text(b, "note", 140, required=False)
        return take(f"{CFG['league']} donation", amount, {"kind": "donation", "donor": donor, "note": note},
                    donor=donor, note=note)

    @app.post("/api/dues")
    def dues():
        user, b = member(), body()
        plan = next((p for p in CFG["plans"] if p["id"] == b.get("plan")), None)
        if not plan or plan["kind"] != user.kind:
            abort(400, "Pick one of your plans.")
        meta = {"kind": "dues", "user_id": str(user.id), "payments": str(plan["payments"])}
        return take(f"{CFG['league']} {SEASON}: {plan['name']}", plan["amount"], meta,
                    monthly=plan["payments"] > 1, user_id=user.id)

    @app.post("/api/cash")
    def cash():
        boss, b = committee(), body()
        user = db.session.get(User, whole(b, "id", 1, 10**9)) or abort(404)
        payments.record(SEASON, "dues", whole(b, "amount", 1, 1000) * 100, "cash", user_id=user.id, recorded_by=boss.id)
        return jsonify(state())

    # Players

    @app.post("/api/waiver")
    def waiver():
        user = member()
        name = text(body(), "name", 80)
        user.waiver_name, user.waiver_season = name, SEASON
        user.waiver_version, user.waiver_at = CFG["waiver_version"], now()
        db.session.commit()
        return jsonify(state())

    @app.post("/api/admit")
    def admit():
        committee()
        user = db.session.get(User, whole(body(), "id", 1, 10**9)) or abort(404)
        user.approved = True
        db.session.commit()
        return jsonify(state())

    @app.get("/api/roster.csv")
    def roster_csv():
        committee()
        paid, out = dues_paid(), io.StringIO()
        w = csv.writer(out)
        w.writerow(["Name", "Team", "Type", "Paid", "Waiver", "Eligible"])
        teams = {t.id: t.name for t in Team.query}
        for u in User.query.order_by(User.name):
            p = person(u, paid)
            # A leading quote stops a spreadsheet from running a name as a formula
            name = "'" + u.name if u.name[0] in "=+-@" else u.name
            w.writerow([name, teams.get(u.team_id, ""), u.kind, p["paid"], p["waiver"], p["eligible"]])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=roster.csv"})

    # Money out

    @app.post("/api/request")
    def ask():
        boss, b = committee(), body()
        db.session.add(SpendRequest(
            season=SEASON, title=text(b, "title", 120), category=text(b, "category", 40),
            vendor=text(b, "vendor", 120, required=False), cents=whole(b, "amount", 1, 20000) * 100, user_id=boss.id))
        db.session.commit()
        return jsonify(state())

    @app.post("/api/approve")
    def approve():
        boss, rid = committee(), whole(body(), "id", 1, 10**9)
        # Lock the row so two approvals at the same moment are both counted
        req = SpendRequest.query.filter_by(id=rid).with_for_update().first() or abort(404)
        if req.user_id == boss.id:
            abort(403, "Someone else has to approve your request.")
        if req.status != "pending" or boss.id in [a.user_id for a in req.approvals]:
            abort(409, "You already approved this one.")
        req.approvals.append(Approval(user_id=boss.id))
        if len(req.approvals) >= setting("approvals"):
            req.status = "approved"
        db.session.commit()
        return jsonify(state())

    @app.post("/api/settings")
    def settings():
        committee()
        b = body()
        for key, low, high in (("goal", 1, 100000), ("eligible", 0, 1000), ("approvals", 1, 10)):
            if key in b:
                db.session.merge(Setting(key=key, value=whole(b, key, low, high)))
        db.session.commit()
        return jsonify(state())

    # Draft

    @app.post("/api/draft")
    def run_draft():
        committee()
        b = body()
        step = b.get("step")
        if step in ("save", "start"):
            draft.setup(SEASON, b.get("teams"), dues_paid(), setting("eligible") * 100)
        if step == "start":
            draft.start(SEASON)
        elif step in ("undo", "finish", "reopen", "reset"):
            getattr(draft, step)(SEASON)
        elif step != "save":
            abort(400, "Unknown step.")
        db.session.commit()
        return jsonify(state())

    @app.post("/api/pick")
    def pick():
        me, b = member(), body()
        draft.pick(SEASON, me, me.role == "committee", whole(b, "id", 1, 10**9), whole(b, "number", 1, 10**6),
                   dues_paid(), setting("eligible") * 100)
        db.session.commit()
        return jsonify(state())

    # Games

    @app.post("/api/score")
    def score():
        committee()
        b = body()
        game = db.session.get(Game, whole(b, "id", 1, 10**9)) or abort(404)
        game.home_score, game.away_score = whole(b, "hs", 0, 200), whole(b, "as", 0, 200)
        db.session.commit()
        return jsonify(state())

    # Setup commands

    @app.cli.command("init-db")
    def init_db():
        db.create_all()

    @app.cli.command("seed-demo")
    def seed_demo():
        """Fill an empty database with made-up people."""
        if not DEMO():
            raise click.ClickException("Set DEMO_MODE=true first.")
        db.create_all()
        if User.query.first():
            click.echo("Already has data, left alone.")
            return
        load_seed()

    @app.cli.command("add-committee")
    @click.argument("name")
    @click.argument("email")
    @click.password_option()
    def add_committee(name, email, password):
        """Create the first committee member."""
        db.session.add(User(name=name, email=email.lower(), role="committee", approved=True,
                            password_hash=generate_password_hash(password)))
        db.session.commit()

    return app


def load_seed():
    seed = json.loads((ROOT.parent / "demo" / "seed.json").read_text())
    for t in seed["teams"]:
        db.session.add(Team(**t))
    db.session.flush()
    for u in seed["users"]:
        db.session.add(User(id=u["id"], name=u["name"], email=u["email"], role=u["role"], kind=u["kind"],
                            approved=u["approved"], team_id=u["team"], waiver_season=SEASON if u["waiver"] else None))
    db.session.flush()
    db.session.add(Draft(season=SEASON, status="before", **seed["draft"]))
    for u in seed["users"]:
        if u["paid"]:
            db.session.add(Payment(season=SEASON, kind="dues", cents=u["paid"] * 100, method="demo", user_id=u["id"]))
    for d in seed["donations"]:
        db.session.add(Payment(season=SEASON, kind="donation", cents=d["amount"] * 100, method="demo",
                               donor=d["name"], note=d["note"]))
    for g in seed["games"]:
        db.session.add(Game(id=g["id"], season=SEASON, week=g["week"], home_id=g["home"], away_id=g["away"],
                            home_score=g["hs"], away_score=g["as"]))
    for r in seed["requests"]:
        db.session.add(SpendRequest(id=r["id"], season=SEASON, title=r["title"], category=r["category"],
                                    vendor=r["vendor"], cents=r["amount"] * 100, status=r["status"], user_id=r["by"],
                                    approvals=[Approval(user_id=a) for a in r["approvals"]]))
    db.session.commit()
