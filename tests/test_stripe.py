"""Sends the app signed events, the way Stripe does."""

import hashlib
import hmac
import json
import time

import pytest
import stripe

from league import payments
from league.models import Payment

SECRET = "whsec_test"


@pytest.fixture
def ring(app, monkeypatch):
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", SECRET)

    def send(kind, obj, secret=SECRET):
        now = int(time.time())
        body = json.dumps({"id": "evt_1", "object": "event", "type": kind, "created": now, "data": {"object": obj}})
        sig = hmac.new(secret.encode(), f"{now}.{body}".encode(), hashlib.sha256).hexdigest()
        return app.test_client().post("/stripe/webhook", data=body, headers={"Stripe-Signature": f"t={now},v1={sig}"})

    return send


GIFT = {"object": "checkout.session", "id": "cs_1", "mode": "payment", "payment_status": "paid", "amount_total": 2500,
        "payment_intent": "pi_1", "metadata": {"kind": "donation", "season": "2027", "donor": "Al", "note": ""}}


def test_the_same_payment_is_only_counted_once(ring):
    assert ring("checkout.session.completed", GIFT).status_code == 204
    assert ring("checkout.session.completed", GIFT).status_code == 204
    assert Payment.query.filter_by(stripe_ref="pi_1").count() == 1


def test_forged_events_are_refused(ring):
    assert ring("checkout.session.completed", GIFT, secret="whsec_wrong").status_code == 400
    assert Payment.query.filter_by(stripe_ref="pi_1").count() == 0


def test_unpaid_checkout_is_not_counted(ring):
    ring("checkout.session.completed", {**GIFT, "payment_status": "unpaid"})
    assert Payment.query.filter_by(stripe_ref="pi_1").count() == 0


@pytest.mark.parametrize("place", ["parent", "older"])
def test_monthly_dues_go_to_the_right_player(ring, place):
    details = {"subscription_details": {"metadata": {"kind": "dues", "user_id": "7", "season": "2027", "payments": "6"}}}
    invoice = {"object": "invoice", "id": "in_1", "amount_paid": 1500, **({"parent": details} if place == "parent" else details)}
    assert ring("invoice.paid", invoice).status_code == 204
    saved = Payment.query.filter_by(stripe_ref="in_1").one()
    assert (saved.user_id, saved.cents, saved.kind) == (7, 1500, "dues")


def test_monthly_plan_stops_after_six_payments(ring, monkeypatch):
    seen = {}
    monkeypatch.setattr(stripe.Subscription, "modify", lambda sub, **k: seen.update(sub=sub, **k))
    ring("checkout.session.completed", {"object": "checkout.session", "id": "cs_2", "mode": "subscription",
                                        "subscription": "sub_1", "metadata": {"payments": "6"}})
    days = (seen["cancel_at"] - time.time()) / 86400
    assert seen["sub"] == "sub_1" and 153 < days < 181  # after the 6th charge, before a 7th


def test_live_keys_are_refused_by_default(app, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_nope")
    with pytest.raises(RuntimeError):
        payments.configure(app)
