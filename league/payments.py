"""Everything that touches Stripe. Card numbers go to Stripe's page, never to us."""

import json
import os
import time

import stripe
from flask import Blueprint, abort, current_app, request
from sqlalchemy.exc import IntegrityError

from league.models import Payment, User, db

bp = Blueprint("payments", __name__)
MONTH = 30.44 * 86400


def configure(app):
    key = os.getenv("STRIPE_SECRET_KEY", "")
    if key and "_test_" not in key and os.getenv("ALLOW_LIVE_PAYMENTS") != "true":
        raise RuntimeError("Live Stripe key found. Set ALLOW_LIVE_PAYMENTS=true when the league has signed off.")
    stripe.api_key = key or None
    app.config["STRIPE_READY"] = bool(key and os.getenv("STRIPE_WEBHOOK_SECRET"))


def record(season, kind, cents, method, ref=None, **extra):
    """Save a payment once. Returns False if this Stripe payment is already saved."""
    db.session.add(Payment(season=season, kind=kind, cents=cents, method=method, stripe_ref=ref, **extra))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if ref and Payment.query.filter_by(stripe_ref=ref).first():
            return False
        raise
    return True


def checkout(label, cents, meta, monthly=False, email=None):
    """Create a Stripe checkout page and return its address."""
    price = {"currency": "usd", "unit_amount": cents, "product_data": {"name": label}}
    base = os.environ["PUBLIC_URL"].rstrip("/")
    args = {
        "mode": "subscription" if monthly else "payment",
        "payment_method_types": ["card"],
        "metadata": meta,
        "success_url": f"{base}/?paid=1#home",
        "cancel_url": f"{base}/#pay",
    }
    if monthly:
        price["recurring"] = {"interval": "month"}
        args["subscription_data"] = {"metadata": meta}
    if email:
        args["customer_email"] = email
    args["line_items"] = [{"price_data": price, "quantity": 1}]
    return stripe.checkout.Session.create(**args).url


def _invoice_meta(invoice):
    """Stripe has moved this field between API versions, so look in each place."""
    parent = (invoice.get("parent") or {}).get("subscription_details") or {}
    older = invoice.get("subscription_details") or {}
    return parent.get("metadata") or older.get("metadata") or {}


@bp.post("/stripe/webhook")
def webhook():
    secret = os.getenv("STRIPE_WEBHOOK_SECRET")
    if not secret:
        abort(503)
    payload = request.get_data()
    try:
        stripe.Webhook.construct_event(payload, request.headers.get("Stripe-Signature", ""), secret)
    except (ValueError, stripe.SignatureVerificationError):
        abort(400)

    event = json.loads(payload)
    obj = event["data"]["object"]

    if event["type"] == "checkout.session.completed":
        meta = obj.get("metadata") or {}
        if obj["mode"] == "subscription":
            # Stop after the agreed number of payments: halfway through the last paid month.
            ends = int(event.get("created", time.time()) + (int(meta["payments"]) - 0.5) * MONTH)
            stripe.Subscription.modify(obj["subscription"], cancel_at=ends, proration_behavior="none")
        elif obj.get("payment_status") == "paid":
            _save(meta, obj["amount_total"], obj["payment_intent"])
    elif event["type"] == "invoice.paid" and obj["amount_paid"] > 0:
        meta = _invoice_meta(obj)
        if meta:
            _save(meta, obj["amount_paid"], obj["id"])
        else:
            current_app.logger.error("invoice %s has no league details, not recorded", obj["id"])
            abort(500)  # Stripe will retry, and shows the failure on its dashboard
    return "", 204


def _save(meta, cents, ref):
    if meta["kind"] == "dues":
        user = db.session.get(User, int(meta["user_id"]))
        if not user:
            abort(500)
        record(meta["season"], "dues", cents, "card", ref, user_id=user.id)
    else:
        record(meta["season"], "donation", cents, "card", ref, donor=meta["donor"], note=meta.get("note", ""))
