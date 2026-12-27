# league-dues

Runs a flag football league: players pay dues, supporters donate, captains draft their teams live, and everyone can see where the money goes.

**[Try the demo](https://ratliffjr-dev.github.io/league-dues/)** (made-up players, no real payments). Use the "View as" menu to switch between player, captain and committee.

![Home page showing the season fund as a football field, with the ball at 78 percent of the goal](docs/screenshots/home.png)

## Why

I built this for a real league that collects cash by hand. One person has to chase about 30 players, and it's hard to see what the money pays for. Here, paying is what puts you in the draft, and every purchase is on the record.

## What it does

- **Dues and donations** by card through Stripe, or cash logged by the committee
- **Eligibility:** a player is cleared once they've paid enough and signed this season's waiver
- **Live draft:** captains take turns, in snake order, picking from players who have paid
- **Spending approvals:** a purchase needs two committee members, and never the person who asked for it
- **Budget planner** that shows whether a dues amount covers the season
- **Scores and standings**

| Live draft | Budget planner |
|---|---|
| ![A captain's phone during the draft, with available players and Draft buttons](docs/screenshots/draft.png) | ![Planner showing the season is $121 short at $15 a month](docs/screenshots/planner.png) |

## How a payment works

```mermaid
sequenceDiagram
    participant P as Player
    participant A as App
    participant S as Stripe
    participant D as MariaDB
    P->>A: Pay dues
    A->>S: Create checkout page
    S-->>P: Card form on Stripe's site
    P->>S: Card details
    S->>A: Signed webhook: paid
    A->>A: Check the signature
    A->>D: Save, with Stripe's payment ID as a unique key
    S->>A: Same webhook again (retry)
    A->>D: Duplicate ID, ignored
```

## Problems worth solving

**The same payment arriving twice.** Stripe can send an event more than once. Each payment's Stripe ID is unique in the database, so a repeat can't be counted again.

**Two captains picking at once.** Each pick locks the draft and says which pick number it's for, so a late or double tap gets refused. In a test on MariaDB, six people picked at the same moment and exactly one went through each time.

**Reading stale data after a lock.** By default, MariaDB can show a waiting request an old copy of the data even after it gets the lock. That could leave a purchase stuck with two approvals and still "pending". The app uses `READ COMMITTED` so it sees what was just saved.

**Faked payments.** Webhooks without a valid Stripe signature are refused before anything is read.

**Real money by accident.** Live Stripe keys are refused unless `ALLOW_LIVE_PAYMENTS=true` is set on purpose.

## Privacy

- Card numbers never touch this app. They're typed on Stripe's page.
- The public page shows donors' names and messages, never amounts.
- Only captains and the committee can see the draft pool, since a missing name means someone hasn't paid.
- Every name, score and dollar in this repo is made up. A league's real settings go in `private/`, which Git ignores.

## Run it

You need Docker.

```
git clone https://github.com/ratliffjr-dev/league-dues.git && cd league-dues
cp .env.example .env
docker compose up --build
```

Open http://localhost:8080. It starts in demo mode with made-up people. Change the two passwords in `.env` before using it for anything else.

<details>
<summary>Test card payments with Stripe</summary>

With a Stripe account in test mode and the [Stripe CLI](https://docs.stripe.com/stripe-cli):

1. Put your test secret key in `.env` as `STRIPE_SECRET_KEY`
2. Run `stripe listen --forward-to localhost:8080/stripe/webhook` and copy the `whsec_...` value it prints into `STRIPE_WEBHOOK_SECRET`
3. Restart, then pay with card `4242 4242 4242 4242`, any future date and any CVC
</details>

<details>
<summary>Run the tests</summary>

```
pip install -r requirements-dev.txt
pytest
```

GitHub Actions runs them on SQLite and MariaDB, then builds the image.
</details>

## Stack

Python and Flask, SQLAlchemy, MariaDB, Stripe, plain JavaScript, Docker Compose, GitHub Actions.

| Path | What's there |
|---|---|
| `league/app.py` | Pages, accounts and rules |
| `league/payments.py` | Everything that touches Stripe |
| `league/draft.py` | Draft order and rules |
| `league/models.py` | Database tables |
| `league/static/` | The screens |
| `demo/` | Builds the demo from the same screens, with a pretend server in the browser |

## Status

Working, and not handling real money yet. Still to do:

- [ ] Full run of card payments and monthly plans in Stripe's test mode
- [ ] Screens for adding the schedule and resetting a password
- [ ] Database migrations and nightly backups
- [ ] Hosting with HTTPS, with login limits set up to work behind a proxy
- [ ] Waiver reviewed by someone qualified. The one in the repo is a placeholder

Built with help from Claude. MIT license.
