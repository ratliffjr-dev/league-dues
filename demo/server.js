// A pretend server for the shareable demo. Same answers as league/app.py, kept in this browser tab.
{
let db = SEED;
db.uid = 1;
db.draft.status = "before"; db.draft.picks = [];
const fresh = structuredClone(db);
let goal = CONFIG.goal;
const U = (id) => db.users.find((u) => u.id === id);
const person = (u) => ({ id: u.id, name: u.name, role: u.role, kind: u.kind, approved: u.approved, team: u.team, paid: u.paid, waiver: u.waiver, eligible: u.approved && u.waiver && u.paid >= CONFIG.eligible });
const sum = (a, k) => a.reduce((s, x) => s + x[k], 0);
const clock = (n) => { const o = db.draft.order, r = Math.floor((n - 1) / o.length), i = (n - 1) % o.length; return r % 2 ? o[o.length - 1 - i] : o[i]; };
const pool = () => { const D = db.draft, gone = [...D.picks.map((p) => p.user), ...Object.values(D.captains)]; return db.users.filter((u) => u.approved && u.paid >= CONFIG.eligible && !gone.includes(u.id)).sort((a, b) => a.name.localeCompare(b.name)); };
function draftView(me, boss) {
  const D = db.draft, free = pool(), number = D.picks.length + 1, on = D.status === "live" && free.length ? clock(number) : null;
  const see = boss || Object.values(D.captains).includes(me.id);
  return { status: D.status, order: D.order, captains: D.captains, clock: on, number, round: Math.floor((number - 1) / D.order.length) + 1, left: free.length,
    can_pick: !!on && (boss || D.captains[on] === me.id),
    pool: see ? free.map((u) => ({ id: u.id, name: u.name, guest: u.kind === "guest", waiver: u.waiver })) : [],
    names: Object.fromEntries(Object.values(D.captains).map((i) => [i, U(i).name])),
    picks: D.picks.map((p, i) => ({ n: i + 1, team: p.team, name: U(p.user).name })),
    sides: D.status === "before" ? Object.fromEntries(db.teams.map((t) => [t.id, db.users.filter((u) => u.team === t.id).map((u) => u.name).sort()])) : {} };
}
const take = (id) => { const team = clock(db.draft.picks.length + 1); db.draft.picks.push({ team, user: id }); U(id).team = team; };
const clearTeams = () => { db.users.forEach((u) => { u.team = null; }); for (const [t, id] of Object.entries(db.draft.captains)) U(id).team = Number(t); };
function state() {
  const me = U(db.uid), boss = me.role === "committee";
  return structuredClone({
    demo: true, me: person(me), plans: CONFIG.plans,
    settings: { league: CONFIG.league, season: CONFIG.season, waiver: CONFIG.waiver, member_label: CONFIG.member_label, give_back: CONFIG.give_back, supporters: CONFIG.supporters, goal, eligible: CONFIG.eligible, approvals: CONFIG.approvals },
    dues: sum(db.users, "paid"), donated: sum(db.donations, "amount"), spent: sum(db.requests.filter((r) => r.status === "approved"), "amount"),
    donors: [...db.donations].reverse().map((d) => boss ? d : { name: d.name, note: d.note }),
    teams: db.teams, games: db.games, draft: draftView(me, boss),
    requests: db.requests.map((r) => ({ ...r, by: U(r.by).name, approvals: r.approvals.map((a) => U(a).name), can_approve: boss && r.status === "pending" && r.by !== me.id && !r.approvals.includes(me.id) })),
    roster: boss ? db.users.map(person).sort((a, b) => a.name.localeCompare(b.name)) : [],
  });
}
const dollars = (n, low, high) => { if (!Number.isInteger(n) || n < low || n > high) throw new Error(`Amount must be a whole number from ${low} to ${high}.`); return n; };
const routes = {
  state() {},
  view_as: (b) => { db.uid = { committee: 2, captain: Object.values(db.draft.captains)[0] ?? 9 }[b.role] ?? 1; },
  donate: (b) => { db.donations.push({ name: b.anonymous ? "Anonymous" : b.name.trim(), amount: dollars(b.amount, 5, 5000), note: b.note }); },
  dues: (b) => { U(db.uid).paid += CONFIG.plans.find((p) => p.id === b.plan).amount; },
  waiver: () => { U(db.uid).waiver = true; },
  cash: (b) => { U(b.id).paid += dollars(b.amount, 1, 1000); },
  admit: (b) => { U(b.id).approved = true; },
  request: (b) => { db.requests.push({ id: db.requests.length + 1, title: b.title, category: b.category, vendor: b.vendor, amount: dollars(b.amount, 1, 20000), by: db.uid, approvals: [], status: "pending" }); },
  approve: (b) => { const r = db.requests.find((x) => x.id === b.id); r.approvals.push(db.uid); if (r.approvals.length >= CONFIG.approvals) r.status = "approved"; },
  score: (b) => { const g = db.games.find((x) => x.id === b.id); g.hs = b.hs; g.as = b.as; },
  draft(b) {
    const D = db.draft;
    if (b.step === "save" || b.step === "start") {
      const caps = b.teams.map((t) => t.captain).filter(Boolean);
      if (b.teams.some((t) => !t.name.trim())) throw new Error("Give every team a name.");
      if (new Set(caps).size !== caps.length) throw new Error("Each team needs its own captain.");
      if (b.step === "start" && caps.length !== b.teams.length) throw new Error("Pick a captain for every team first.");
      D.order = []; D.captains = {};
      for (const t of b.teams) {
        let team = db.teams.find((x) => x.id === t.id);
        if (!team) db.teams.push(team = { id: db.teams.length + 1 });
        team.name = t.name.trim(); D.order.push(team.id);
        if (t.captain) D.captains[team.id] = t.captain;
      }
      if (b.step === "start") { clearTeams(); D.status = "live"; }
    }
    if (b.step === "undo" && D.picks.length) U(D.picks.pop().user).team = null;
    if (b.step === "finish") D.status = "done";
    if (b.step === "reopen") D.status = "live";
    if (b.step === "reset") { D.picks = []; clearTeams(); D.status = "before"; }
  },
  pick(b) {
    take(b.id);
    // Viewing as a captain, the other captains pick for themselves until it's your turn again
    if (U(db.uid).role !== "committee") while (pool().length && db.draft.captains[clock(db.draft.picks.length + 1)] !== db.uid) { const p = pool(); take(p[Math.floor(Math.random() * p.length)].id); }
  },
  settings: (b) => { goal = b.goal; },
};
window.DemoServer = async (path, body) => { routes[path](body); return state(); };
window.DemoServer.dump = () => ({ db, goal });
window.DemoServer.restore = (s) => { if (s) { db = { ...fresh, ...s.db }; goal = s.goal; } };
}
