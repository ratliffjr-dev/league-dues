from datetime import UTC, datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def now():
    return datetime.now(UTC).replace(tzinfo=None)


class Setting(db.Model):
    key = db.Column(db.String(40), primary_key=True)
    value = db.Column(db.Integer, nullable=False)


class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), nullable=False)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(190), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False, default="!")
    role = db.Column(db.String(12), nullable=False, default="player")  # player, committee
    kind = db.Column(db.String(12), nullable=False, default="member")  # member, guest
    approved = db.Column(db.Boolean, nullable=False, default=False)
    team_id = db.Column(db.ForeignKey("team.id"))
    waiver_season = db.Column(db.String(10))
    waiver_name = db.Column(db.String(80))
    waiver_version = db.Column(db.String(20))
    waiver_at = db.Column(db.DateTime)


class Payment(db.Model):
    """Money is stored in cents, so totals never pick up rounding errors."""

    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.String(10), nullable=False, index=True)
    kind = db.Column(db.String(10), nullable=False)  # dues, donation
    cents = db.Column(db.Integer, nullable=False)
    method = db.Column(db.String(10), nullable=False)  # card, cash, demo
    user_id = db.Column(db.ForeignKey("user.id"), index=True)
    donor = db.Column(db.String(80))
    note = db.Column(db.String(140))
    # Stripe's id for this payment. UNIQUE is what stops a repeated webhook
    # from counting the same money twice.
    stripe_ref = db.Column(db.String(190), unique=True)
    recorded_by = db.Column(db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class SpendRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.String(10), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    vendor = db.Column(db.String(120), nullable=False, default="")
    cents = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(10), nullable=False, default="pending")
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    user = db.relationship(User)
    approvals = db.relationship("Approval", order_by="Approval.id")


class Approval(db.Model):
    __table_args__ = (db.UniqueConstraint("request_id", "user_id"),)
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.ForeignKey("spend_request.id"), nullable=False)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    user = db.relationship(User)


class Draft(db.Model):
    """One draft per season. order is a list of team ids, captains maps team id to player id."""

    season = db.Column(db.String(10), primary_key=True)
    status = db.Column(db.String(10), nullable=False, default="before")  # before, live, done
    order = db.Column(db.JSON, nullable=False, default=list)
    captains = db.Column(db.JSON, nullable=False, default=dict)


class Pick(db.Model):
    # The database itself refuses a player picked twice, or two picks in the same slot
    __table_args__ = (db.UniqueConstraint("season", "user_id"), db.UniqueConstraint("season", "number"))
    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.String(10), nullable=False)
    number = db.Column(db.Integer, nullable=False)
    team_id = db.Column(db.ForeignKey("team.id"), nullable=False)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    season = db.Column(db.String(10), nullable=False, index=True)
    week = db.Column(db.Integer, nullable=False)
    home_id = db.Column(db.ForeignKey("team.id"), nullable=False)
    away_id = db.Column(db.ForeignKey("team.id"), nullable=False)
    home_score = db.Column(db.Integer)
    away_score = db.Column(db.Integer)
