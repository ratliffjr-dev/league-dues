"""Writes seed.json: made-up people and money, shared by the server demo and the browser demo."""

import json
import pathlib

FIRST = [
    "Marcus",
    "Devin",
    "Andre",
    "Terrence",
    "Malik",
    "Jordan",
    "Corey",
    "Isaiah",
    "Darnell",
    "Xavier",
    "Quentin",
    "Reggie",
    "Miles",
    "Trey",
    "Elijah",
    "Vince",
    "Omar",
    "Lamont",
    "Kendrick",
    "Shawn",
    "Byron",
    "Curtis",
    "Jalen",
    "Theo",
    "Wes",
    "Dante",
    "Nate",
    "Roland",
    "Greg",
    "Hakeem",
    "Leon",
    "Percy",
]
LAST = [
    "Hale",
    "Cole",
    "Banks",
    "Whitlow",
    "Price",
    "Sutter",
    "Vaughn",
    "Mercer",
    "Doyle",
    "Lang",
    "Rhodes",
    "Tate",
    "Boone",
    "Avery",
    "Knox",
    "Ellery",
    "Finch",
    "Garland",
    "Hobbs",
    "Ingram",
    "Jessup",
    "Kirby",
    "Lowell",
    "Maddox",
    "Nash",
    "Oakes",
    "Pruitt",
    "Quarles",
    "Redd",
    "Sayles",
    "Tully",
    "Upton",
]
TEAMS = ["Blitz", "Audible", "Red Zone", "Hail Mary"]
# dues paid so far, repeated down the roster: on track, ahead, behind, nothing yet
PAID = [60, 80, 75, 45, 60, 100, 15, 60, 80, 0, 60, 75, 40, 60, 90, 60]
GUESTS = {7, 15, 22, 29}

users = []
for i, (f, l) in enumerate(zip(FIRST, LAST)):
    guest = i in GUESTS
    users.append(
        {
            "id": i + 1,
            "name": f"{f} {l}",
            "email": f"{f}.{l}@example.com".lower(),
            "role": "committee" if i in (1, 4, 10) else "player",
            "kind": "guest" if guest else "member",
            "approved": i != 31,
            "team": i % 4 + 1,
            "waiver": i not in (0, 6, 9, 12, 19, 25, 31),
            "paid": 0 if i == 31 else 140 if guest and i != 22 else PAID[i % 16],
        }
    )

games = []
fixtures = [((1, 2), (3, 4)), ((1, 3), (2, 4)), ((1, 4), (2, 3))] * 2
scores = [((24, 18), (12, 30)), ((20, 20), (14, 28)), ((31, 24), (18, 12)), ((27, 21), (16, 22))]
for w, pair in enumerate(fixtures):
    for n, (h, a) in enumerate(pair):
        s = scores[w][n] if w < 4 else (None, None)
        games.append({"id": len(games) + 1, "week": w + 1, "home": h, "away": a, "hs": s[0], "as": s[1]})

donations = [
    {"name": "Team of '04", "amount": 150, "note": "For the rings. Make it count."},
    {"name": "Harold Bright", "amount": 50, "note": "Still got the best arm in league history."},
    {"name": "Anonymous", "amount": 100, "note": ""},
    {"name": "Winston Pike", "amount": 25, "note": "Cookout money. Save me a plate."},
    {"name": "Calvin Rourke", "amount": 40, "note": ""},
]
requests = [
    {
        "id": 1,
        "title": "Flags, cones and two game balls",
        "category": "Equipment",
        "vendor": "Sporting goods store",
        "amount": 185,
        "by": 5,
        "approvals": [2, 11],
        "status": "approved",
    },
    {
        "id": 2,
        "title": "Jerseys for all four teams",
        "category": "Jerseys",
        "vendor": "Print shop quote",
        "amount": 930,
        "by": 5,
        "approvals": [2, 11],
        "status": "approved",
    },
    {
        "id": 3,
        "title": "Championship rings",
        "category": "Rings",
        "vendor": "Ring company quote",
        "amount": 480,
        "by": 5,
        "approvals": [11],
        "status": "pending",
    },
    {
        "id": 4,
        "title": "Cookout food and drinks",
        "category": "Cookout",
        "vendor": "Wholesale club",
        "amount": 275,
        "by": 11,
        "approvals": [],
        "status": "pending",
    },
]
draft = {"order": [1, 3, 2, 4], "captains": {"1": 9, "3": 3, "2": 6, "4": 12}}
seed = {
    "teams": [{"id": i + 1, "name": t} for i, t in enumerate(TEAMS)],
    "users": users,
    "games": games,
    "donations": donations,
    "requests": requests,
    "draft": draft,
}
out = pathlib.Path(__file__).with_name("seed.json")
out.write_text(json.dumps(seed, indent=1))
print("dues", sum(u["paid"] for u in users), "donations", sum(d["amount"] for d in donations))
