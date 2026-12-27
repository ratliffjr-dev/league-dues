{
const $ = (s) => document.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const usd = (n) => (n < 0 ? "-$" : "$") + Math.abs(n).toLocaleString("en-US", Number.isInteger(n) ? {} : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const count = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

let S = null;
let find = "", show = "all", amount = 25, seek = "", setup = null, calls = 0;
// Starting guesses for the planner. Replace them with real quotes.
let plan = {
  players: 32, monthly: 15, months: 6, gifts: 300,
  costs: [["Jerseys, all four teams", 960], ["Championship rings", 480], ["Flags, cones and balls", 200], ["Field and permits", 300], ["Cookout", 300], ["Scores table", 150], ["MVP and player awards", 150], ["Trophy", 120], ["Winners' pot", 0], ["Giving back", 500]],
};

// The demo page swaps this for a pretend server that lives in the browser.
async function send(path, body) {
  if (window.DemoServer) return window.DemoServer(path, body);
  const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-League": "1" }, body: JSON.stringify(body) } : {});
  const data = await r.json().catch(() => ({ error: "Something went wrong. Try again." }));
  if (!r.ok) throw new Error(data.error);
  return data;
}

async function act(path, body, done) {
  calls++;
  const data = await send(path, body);
  if (data.url) { location.href = data.url; return; }
  S = data;
  draw();
  if (done) toast(done);
}

let timer;
function toast(msg) {
  $("#toast").textContent = msg;
  $("#toast").classList.add("on");
  clearTimeout(timer);
  timer = setTimeout(() => $("#toast").classList.remove("on"), 3200);
}

const boss = () => S.me?.approved && S.me.role === "committee";
const captain = () => !boss() && Object.values(S.draft?.captains ?? {}).includes(S.me?.id);
const tabs = () => [["home", "Home"], ["pay", "Pay"], ["scores", "Scores"], ["money", "Money"], ...(S.draft ? [["draft", "Draft"]] : []), ...(boss() ? [["roster", "Roster"], ["planner", "Planner"]] : [])];
const tab = () => { const t = location.hash.slice(1); return tabs().some(([k]) => k === t) ? t : "home"; };
const teamName = (id) => S.teams.find((t) => t.id === id)?.name ?? "No team yet";

function standings() {
  const t = Object.fromEntries(S.teams.map((x) => [x.id, { name: x.name, w: 0, l: 0, t: 0, pf: 0, pa: 0 }]));
  for (const g of S.games) {
    if (g.hs == null) continue;
    const h = t[g.home], a = t[g.away];
    h.pf += g.hs; h.pa += g.as; a.pf += g.as; a.pa += g.hs;
    if (g.hs === g.as) { h.t++; a.t++; } else { (g.hs > g.as ? h : a).w++; (g.hs > g.as ? a : h).l++; }
  }
  return Object.values(t).sort((x, y) => (y.w + y.t / 2) - (x.w + x.t / 2) || (y.pf - y.pa) - (x.pf - x.pa));
}

const ball = `<svg class="ball" viewBox="0 0 100 62" aria-hidden="true"><path d="M2 31Q24 0 50 1T98 31Q76 61 50 61T2 31Z" fill="#8a4522"/><path d="M2 31Q24 61 50 61T98 31Q74 46 50 46T2 31Z" fill="#6b3216"/><path d="M19 12q6 19 0 38M81 12q-6 19 0 38" stroke="#fff" stroke-width="5" fill="none"/><path d="M34 27h32M40 21v12M47 21v12M54 21v12M61 21v12" stroke="#fff" stroke-width="3.5" stroke-linecap="round"/></svg>`;

const table = () => `<table><thead><tr><th>Team</th><th class="n">W-L-T</th><th class="n">For</th><th class="n">Against</th></tr></thead><tbody>${standings().map((t) => `<tr><td><b>${esc(t.name)}</b></td><td class="n">${t.w}-${t.l}-${t.t}</td><td class="n">${t.pf}</td><td class="n">${t.pa}</td></tr>`).join("")}</tbody></table>`;

function mine() {
  const m = S.me, need = S.settings.eligible;
  if (!m) return `<h2>Playing this season?</h2><p>Make an account to pay dues, sign the waiver and see your team.</p><button data-do="signup">Create an account</button>`;
  if (!m.approved) return `<h2>You're almost in</h2><p>The committee has to confirm you before you can pay dues or play.</p>`;
  const left = Math.max(0, need - m.paid);
  return `<h2>${m.eligible ? "You're cleared to play" : "Not cleared to play yet"}</h2>
    <div class="item split"><div><b>Dues</b><p class="soft">${left ? `${usd(left)} more to be eligible` : "You've paid enough to play"}</p></div><span class="tag ${left ? "bad" : "ok"}">${usd(m.paid)} paid</span></div>
    <div class="item split"><div><b>Waiver</b><p class="soft">${m.waiver ? "Signed for this season" : "Sign it before your first game"}</p></div>${m.waiver ? `<span class="tag ok">Done</span>` : `<button data-do="waiver">Read and sign</button>`}</div>
    <div class="item split"><div><b>Team</b><p class="soft">Redrafted every season</p></div><span class="tag">${esc(teamName(m.team))}</span></div>`;
}

const views = {
  home() {
    const total = S.dues + S.donated, goal = S.settings.goal, pct = Math.min(100, total / goal * 100), x = pct * 0.9;
    const marks = [10, 20, 30, 40, 50, 40, 30, 20, 10];
    return `<section class="field"><div class="wrap">
      <h1>${total >= goal ? "Touchdown. The season is paid for." : `${usd(goal - total)} to go for the ${esc(S.settings.season)} season`}</h1>
      <div class="pitch" role="img" aria-label="${Math.round(pct)} percent of the season goal raised">
        <div class="gone" style="width:${x}%"></div>
        ${marks.map((m, i) => `<i style="left:${(i + 1) * 9}%"></i>${i % 2 ? "" : `<u style="left:${(i + 1) * 9}%">${m}</u>`}`).join("")}
        <div class="end">Paid for</div><div style="position:absolute;inset:0"><div style="position:absolute;left:${Math.max(5, x)}%;top:36%">${ball.replace('class="ball"', 'class="ball" style="top:0"')}</div></div>
      </div>
      <div class="score"><div><span class="big">${usd(total)}</span><p>raised of ${usd(goal)}: ${usd(S.dues)} in dues, ${usd(S.donated)} donated</p></div><a class="btn" href="#pay">Chip in</a></div>
    </div></section>
    <div class="wrap"><div class="cols"><section>${mine()}</section>
      <section><h2>Standings</h2>${table()}</section></div>
      <section><h2>Thank you</h2>${S.donors.length ? S.donors.slice(0, 6).map((d) => `<div class="item split"><div><b>${esc(d.name)}</b>${d.note ? `<p class="soft">${esc(d.note)}</p>` : ""}</div>${d.amount ? `<span class="tag num">${usd(d.amount)}</span>` : ""}</div>`).join("") : "<p>No donations yet. Be the first.</p>"}</section></div>`;
  },

  pay() {
    const m = S.me, plans = S.plans.filter((p) => !m || p.kind === m.kind);
    return `<div class="wrap"><h1>Pay dues or donate</h1><div class="cols">
      <section class="stackv"><h2>Season dues</h2><p>${usd(S.settings.eligible)} and a signed waiver makes you eligible to play.</p>
      ${plans.map((p) => `<div class="plan"><h3>${esc(p.name)}</h3><p class="soft">${esc(p.about)}</p><button data-do="dues" data-id="${esc(p.id)}">${p.payments > 1 ? `Start at ${usd(p.amount)} a month` : `Pay ${usd(p.amount)}`}</button></div>`).join("")}
      <p class="soft small">Paying cash? Hand it to the committee and they'll log it here.</p></section>
      <section><h2>Donate</h2><p>For ${esc(S.settings.supporters)}.</p>
      <form id="give" class="stackv"><div class="pick">${[10, 25, 50, 100].map((a) => `<button type="button" class="quiet" data-do="amt" data-id="${a}" aria-pressed="${a === amount}">$${a}</button>`).join("")}</div>
        <label>Amount in dollars<input id="g-amt" name="amount" type="number" min="5" max="5000" step="1" value="${amount}" required></label>
        <label>Your name<input id="g-name" name="name" maxlength="80" autocomplete="name"></label>
        <label><input id="g-anon" name="anonymous" type="checkbox">Keep my name off the page</label>
        <label>Message, if you want<input id="g-note" name="note" maxlength="140"></label>
        <p class="err" role="alert"></p><button>Donate</button>
        <p class="soft small">Your name and message show on the home page. The amount doesn't.</p></form></section></div></div>`;
  },

  scores() {
    const weeks = [...new Set(S.games.map((g) => g.week))];
    return `<div class="wrap"><h1>Scores and standings</h1><section>${table()}</section><div class="cols">${weeks.map((w) => `<section><h3>Week ${w}</h3>${S.games.filter((g) => g.week === w).map((g) => `<div class="game"><b>${esc(teamName(g.home))}</b><span class="s">${g.hs == null ? "vs" : `${g.hs} - ${g.as}`}</span><b>${esc(teamName(g.away))}</b>${boss() ? `<button class="quiet" data-do="score" data-id="${g.id}">${g.hs == null ? "Add score" : "Fix score"}</button>` : ""}</div>`).join("")}</section>`).join("") || "<p>The schedule isn't up yet.</p>"}</div></div>`;
  },

  money() {
    const total = S.dues + S.donated, left = total - S.spent;
    if (!S.me?.approved) return `<div class="wrap"><h1>Where the money goes</h1><p>${usd(total)} has come in and ${usd(S.spent)} has been approved to spend. Sign in to see every purchase.</p></div>`;
    const wait = S.requests.filter((r) => r.status === "pending"), done = S.requests.filter((r) => r.status === "approved");
    const line = (r) => `<div class="item"><div class="split"><div><b>${esc(r.title)}</b><p class="soft">${esc(r.category)}${r.vendor ? `, ${esc(r.vendor)}` : ""}</p></div><b class="num">${usd(r.amount)}</b></div>
      <div class="split" style="margin-top:8px"><span class="small soft">Asked by ${esc(r.by)}. ${r.approvals.length ? `Approved by ${r.approvals.map(esc).join(" and ")}` : "No approvals yet"}</span>${r.can_approve ? `<button data-do="approve" data-id="${r.id}">Approve</button>` : r.status === "pending" ? `<span class="tag">${r.approvals.length} of ${S.settings.approvals}</span>` : ""}</div></div>`;
    const w = (n) => total ? Math.min(100, n / total * 100) : 0;
    return `<div class="wrap"><h1>${usd(left)} left to spend</h1>
      <section class="stackv"><div class="bar"><b class="hot" style="width:${w(S.spent)}%"></b></div><p>${usd(total)} came in. ${usd(S.spent)} is approved to spend. Every purchase needs ${count(S.settings.approvals, "committee approval")} from people other than the one asking.</p>${boss() ? `<button data-do="request">Request a purchase</button>` : ""}</section>
      <div class="cols"><section><h2>Waiting on approval</h2>${wait.map(line).join("") || "<p>Nothing waiting.</p>"}</section><section><h2>Approved</h2>${done.map(line).join("") || "<p>Nothing approved yet.</p>"}</section></div></div>`;
  },

  roster() {
    const need = S.settings.eligible, R = S.roster, ok = R.filter((p) => p.eligible).length;
    const status = (p) => !p.approved ? ["new", "Needs approval"] : p.eligible ? ["ok", "Cleared"] : p.paid < need ? ["owes", p.paid ? `Owes ${usd(need - p.paid)}` : "Hasn't paid"] : ["waiver", "No waiver"];
    const list = R.filter((p) => (show === "all" || status(p)[0] === show) && p.name.toLowerCase().includes(find.toLowerCase()));
    return `<div class="wrap"><h1>${ok} of ${R.length} cleared to play</h1>
      <div class="cols"><label>Find a player<input id="r-find" type="search" value="${esc(find)}"></label><label>Show<select id="r-show">${[["all", "Everyone"], ["owes", "Owes money"], ["waiver", "No waiver"], ["ok", "Cleared"], ["new", "Needs approval"]].map(([k, v]) => `<option value="${k}"${k === show ? " selected" : ""}>${v}</option>`).join("")}</select></label></div>
      <div class="row"><button class="quiet" data-do="nudge">Copy a reminder for who owes</button>${window.DemoServer ? "" : `<a class="btn quiet" href="/api/roster.csv">Download the list</a>`}</div>
      <table class="stack"><thead><tr><th>Player</th><th>Status</th><th>Team</th><th></th></tr></thead><tbody id="r-body">${list.map((p) => { const [k, t] = status(p); return `<tr><td><b>${esc(p.name)}</b></td><td><span class="tag ${k === "ok" ? "ok" : "bad"}">${t}</span></td><td class="soft">${esc(teamName(p.team))}${p.kind === "guest" ? ", guest" : ""}, ${usd(p.paid)} paid</td><td class="right">${p.approved ? `<button class="quiet" data-do="cash" data-id="${p.id}">Log cash</button>` : `<button data-do="admit" data-id="${p.id}">Approve</button>`}</td></tr>`; }).join("") || `<tr><td>No one matches.</td></tr>`}</tbody></table></div>`;
  },

  draft() {
    const D = S.draft, cap = (id) => D.names[D.captains[id]];
    const side = (id) => D.status === "before" ? D.sides[id] ?? [] : D.picks.filter((p) => p.team === id).map((p) => p.name);
    const rosters = `<div class="cols">${(D.order.length ? D.order : S.teams.map((t) => t.id)).map((id) => { const c = cap(id), who = side(id).filter((n) => n !== c); return `<section class="squad ${id === D.clock ? "up" : ""}"><h3>${esc(teamName(id))}</h3><p class="soft">${c ? `Captain: ${esc(c)}` : "No captain yet"}</p><ol>${who.map((n) => `<li>${esc(n)}</li>`).join("")}</ol></section>`; }).join("")}</div>`;
    if (D.status === "before") {
      if (!boss()) return `<div class="wrap"><h1>The draft hasn't started</h1><p>${count(D.left, "paid player")} in the pool so far. You need ${usd(S.settings.eligible)} in to be picked.</p><section><h2>Teams right now</h2>${rosters}</section></div>`;
      setup ??= (D.order.length ? D.order : S.teams.map((t) => t.id)).map((id) => ({ id, name: teamName(id), captain: D.captains[id] ?? 0 }));
      const paid = S.roster.filter((p) => p.approved && p.paid >= S.settings.eligible);
      return `<div class="wrap"><h1>Set up the draft</h1><p>Only players who have paid ${usd(S.settings.eligible)} can be picked. Teams pick in this order, then it flips each round so nobody is always last.</p>
        <section>${setup.map((t, i) => `<div class="teamrow"><b class="big">${i + 1}</b><label>Team<input id="t-name-${i}" data-tname="${i}" maxlength="60" value="${esc(t.name)}"></label><label>Captain<select id="t-cap-${i}" data-tcap="${i}"><option value="0">Choose a captain</option>${paid.map((p) => `<option value="${p.id}"${p.id === t.captain ? " selected" : ""}>${esc(p.name)}</option>`).join("")}</select></label></div>`).join("")}</section>
        <div class="row"><button data-do="startdraft">Start the draft</button><button class="quiet" data-do="shuffle">Shuffle the order</button><button class="quiet" data-do="addteam">Add a team</button><button class="quiet" data-do="savedraft">Save for later</button></div>
        <p class="soft small">Starting clears the current teams and puts every paid player back in the pool.</p></div>`;
    }
    const rows = D.pool.filter((p) => p.name.toLowerCase().includes(seek.toLowerCase())), last = D.picks.at(-1);
    const head = D.status === "done" ? "Teams are set" : D.clock ? `${esc(teamName(D.clock))} is on the clock` : "Everyone who paid is on a team";
    const sub = D.status === "done" ? (D.left ? `${count(D.left, "player")} paid since the draft and still need${D.left === 1 ? "s" : ""} a team.` : `${count(D.picks.length, "player")} drafted.`) : D.clock ? `Round ${D.round}, pick ${D.number}. ${D.can_pick && !boss() ? "It's your pick." : `${esc(cap(D.clock))} is choosing.`}` : "Finish the draft, or wait for late payments.";
    return `<section class="field"><div class="wrap"><h1>${head}</h1><p>${sub}</p>${last ? `<p>Last pick: <b>${esc(last.name)}</b> to ${esc(teamName(last.team))}</p>` : ""}
      ${boss() ? `<div class="row" style="margin-top:18px">${D.status === "live" ? `${D.can_pick ? `<button data-do="random">Pick at random</button>` : ""}${last ? `<button class="quiet" data-do="step" data-id="undo">Undo last pick</button>` : ""}<button class="quiet" data-do="step" data-id="finish">Finish</button>` : D.left ? `<button data-do="step" data-id="reopen">Reopen for late players</button>` : ""}<button class="quiet" data-do="redo">Start over</button></div>` : ""}</div></section>
      <div class="wrap">${D.status === "live" && D.pool.length ? `<section><h2>${count(D.left, "player")} available</h2><label>Find a player<input id="d-seek" type="search" value="${esc(seek)}"></label><div class="pool">${rows.map((p) => `<div class="item split"><div><b>${esc(p.name)}</b>${p.guest || !p.waiver ? `<p class="small soft">${[p.guest && "Guest", !p.waiver && "Still needs to sign the waiver"].filter(Boolean).join(". ")}</p>` : ""}</div>${D.can_pick ? `<button data-do="pick" data-id="${p.id}" aria-label="Draft ${esc(p.name)}">Draft</button>` : ""}</div>`).join("") || "<p>No one matches.</p>"}</div></section>` : ""}
      <section><h2>Teams</h2>${rosters}</section></div>`;
  },

  planner() {
    return `<div class="wrap"><h1>What should dues be?</h1><p>Move the numbers until the season is covered. These costs are rough guesses, so swap in real quotes.</p>
      <div class="cols"><section class="stackv">
        ${[["monthly", "Dues per month", 5, 40, 1], ["months", "Number of payments", 1, 12, 1], ["players", "Players paying", 10, 50, 1], ["gifts", "Donations expected", 0, 3000, 50]].map(([k, l, a, b, s]) => `<label>${l}: <span id="o-${k}"></span><input id="p-${k}" data-plan="${k}" type="range" min="${a}" max="${b}" step="${s}" value="${plan[k]}"></label>`).join("")}
        <div id="verdict" aria-live="polite"></div></section>
      <section><h2>Season costs</h2>${plan.costs.map(([n, c], i) => `<div class="cost"><input id="cn-${i}" data-cn="${i}" value="${esc(n)}" aria-label="Cost name"><input id="cc-${i}" data-cc="${i}" type="number" min="0" value="${c}" aria-label="Dollars for ${esc(n)}"><button class="quiet" data-do="rmcost" data-id="${i}" aria-label="Remove ${esc(n)}">✕</button></div>`).join("")}
        <p style="margin-top:12px"><button class="quiet" data-do="addcost">Add a cost</button></p></section></div>
      <section><h2>How the options compare</h2><div id="compare"></div></section></div>`;
  },
};

// Stripe's standard US card fee. Check your account for the real rate.
const net = (each, times, people) => people * times * (each - (each * 0.029 + 0.30));
const cost = () => plan.costs.reduce((s, [, c]) => s + (Number(c) || 0), 0);

function calc() {
  if (!$("#verdict")) return;
  const need = cost(), have = net(plan.monthly, plan.months, plan.players) + plan.gifts, gap = Math.round(have - need);
  $("#o-monthly").textContent = usd(plan.monthly); $("#o-months").textContent = plan.months;
  $("#o-players").textContent = plan.players; $("#o-gifts").textContent = usd(plan.gifts);
  const min = Math.max(0, Math.ceil(((need - plan.gifts) / (plan.players * plan.months) + 0.30) / 0.971));
  $("#verdict").innerHTML = `<div class="verdict ${gap < 0 ? "short" : ""}"><h2>${gap < 0 ? `${usd(-gap)} short` : `Covered, with ${usd(gap)} left over`}</h2><p>Costs are ${usd(need)}. This brings in about ${usd(Math.round(have))} after card fees. Each player pays ${usd(plan.monthly * plan.months)} for the season.</p><p>${gap < 0 ? `It takes ${usd(min)} a month to cover everything.` : `Leftover money can go to ${esc(S.settings.give_back)}.`}</p><p><button data-do="goal" ${need < 1 ? "disabled" : ""}>Make ${usd(need)} the season goal</button></p></div>`;
  const opts = [["$60 flat, one payment", 60, 1], ["$15 a month, 6 payments", 15, 6], ["$20 a month, 6 payments", 20, 6]].map(([n, a, t]) => [n, a * t, Math.round(net(a, t, plan.players) + plan.gifts)]);
  const top = Math.max(need, ...opts.map((o) => o[2]), 1);
  $("#compare").innerHTML = opts.map(([n, each, got]) => `<div class="item"><div class="split"><b>${n}</b><span class="tag num ${got < need ? "bad" : "ok"}">${got < need ? `${usd(need - got)} short` : `${usd(got - need)} over`}</span></div><div class="bar" style="margin:8px 0"><b class="${got < need ? "hot" : ""}" style="width:${got / top * 100}%"></b></div><p class="soft small">${usd(each)} per player brings in about ${usd(got)}, counting donations</p></div>`).join("");
}

function draw() {
  const t = tab(), at = document.activeElement?.id, spot = document.activeElement?.selectionStart;
  $("#brand").textContent = document.title = S.settings.league;
  $("#nav").innerHTML = tabs().map(([k, l]) => `<a href="#${k}"${k === t ? ' aria-current="page"' : ""}>${l}</a>`).join("");
  { const n = $("#nav"), c = n.querySelector("[aria-current]"); n.scrollLeft = c.offsetLeft - (n.clientWidth - c.offsetWidth) / 2; }
  $("#who").innerHTML = S.demo ? `<label for="as">View as</label><select id="as"><option value="player"${boss() || captain() ? "" : " selected"}>Player</option><option value="captain"${captain() ? " selected" : ""}>Captain</option><option value="committee"${boss() ? " selected" : ""}>Committee</option></select>` : S.me ? `<span>${esc(S.me.name)}</span><button data-do="logout">Sign out</button>` : `<button data-do="login">Sign in</button>`;
  $("#main").innerHTML = (S.demo ? `<p class="sample">Demo. The players, scores and money are made up, and no card is ever charged.</p>` : "") + views[t]();
  calc();
  // Redrawing replaces the box you were typing in, so put the cursor back
  if (at && $("#main").contains(document.getElementById(at))) { const el = document.getElementById(at); el.focus({ preventScroll: true }); if (typeof spot === "number") try { el.setSelectionRange(spot, spot); } catch { /* not a text box */ } }
}

// Pop-up forms
let onsave = null;
function ask(title, html, button, save) {
  onsave = save;
  $("#dlg").innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(title)}</h2>${html}<p class="err" role="alert"></p><div class="row"><button>${esc(button)}</button><button type="button" class="quiet" data-do="close">Cancel</button></div></form>`;
  $("#dlg").showModal();
}
const field = (n, l, a = "") => `<label>${l}<input id="d-${n}" name="${n}" ${a} required></label>`;

const acts = {
  close: () => $("#dlg").close(),
  logout: () => act("logout", {}),
  login: () => ask("Sign in", field("email", "Email", 'type="email" autocomplete="email"') + field("password", "Password", 'type="password" autocomplete="current-password"') + `<p class="small">New here? <button type="button" class="quiet" data-do="signup">Create an account</button></p>`, "Sign in", (f) => act("login", f)),
  signup: () => ask("Create an account", field("name", "Full name", 'maxlength="80" autocomplete="name"') + field("email", "Email", 'type="email" autocomplete="email"') + field("password", "Password, 10 characters or more", 'type="password" minlength="10" autocomplete="new-password"') + `<label>I'm a<select id="d-kind" name="kind"><option value="member">${esc(S.settings.member_label)}</option><option value="guest">Guest player</option></select></label>`, "Create account", (f) => act("signup", f, "Account created. The committee will approve it.")),
  amt: (v) => { amount = Number(v); $("#g-amt").value = v; document.querySelectorAll('[data-do="amt"]').forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === v)); },
  dues(id) {
    if (!S.me) return acts.signup();
    const p = S.plans.find((x) => x.id === id);
    ask(p.name, `<p>${esc(p.about)}.</p>${S.demo && !S.card ? "<p>In the real app, this opens Stripe's secure card page. Here it just adds the first payment.</p>" : "<p>Next you'll enter your card on Stripe's secure page.</p>"}`, S.demo && !S.card ? `Pretend to pay ${usd(p.amount)}` : "Go to payment", () => act("dues", { plan: id }, `${usd(p.amount)} payment added`));
  },
  waiver: () => ask("Season waiver", `<p class="waiver">${esc(S.settings.waiver)}</p>` + field("name", "Type your full name to sign", 'maxlength="80"'), "Sign", (f) => act("waiver", f, "Waiver signed")),
  approve: (id) => act("approve", { id: Number(id) }, "Approved"),
  admit: (id) => act("admit", { id: Number(id) }, "Player approved"),
  cash(id) {
    const p = S.roster.find((x) => x.id === Number(id));
    ask(`Log cash from ${p.name}`, field("amount", "Dollars received", 'type="number" min="1" max="1000" step="1"'), "Save", (f) => act("cash", { id: p.id, amount: Number(f.amount) }, `${usd(Number(f.amount))} logged for ${p.name}`));
  },
  score(id) {
    const g = S.games.find((x) => x.id === Number(id));
    ask(`Week ${g.week} score`, field("hs", esc(teamName(g.home)), `type="number" min="0" max="200" value="${g.hs ?? ""}"`) + field("as", esc(teamName(g.away)), `type="number" min="0" max="200" value="${g.as ?? ""}"`), "Save score", (f) => act("score", { id: g.id, hs: Number(f.hs), as: Number(f.as) }, "Score saved"));
  },
  request: () => ask("Request a purchase", field("title", "What is it?", 'maxlength="120"') + field("amount", "Cost in dollars", 'type="number" min="1" max="20000" step="1"') + `<label>Category<select id="d-cat" name="category">${["Equipment", "Jerseys", "Rings", "Awards", "Field", "Cookout", "Giving back", "Other"].map((c) => `<option>${c}</option>`).join("")}</select></label><label>Where from?<input id="d-vendor" name="vendor" maxlength="120"></label>`, "Send for approval", (f) => act("request", { ...f, amount: Number(f.amount) }, "Sent for approval")),
  startdraft: async () => { await act("draft", { step: "start", teams: setup }, "The draft is live"); setup = null; scrollTo(0, 0); },
  savedraft: async () => { await act("draft", { step: "save", teams: setup }, "Saved"); setup = null; draw(); },
  shuffle: () => { for (let i = setup.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [setup[i], setup[j]] = [setup[j], setup[i]]; } draw(); },
  addteam: () => { if (setup.length < 12) setup.push({ id: 0, name: `Team ${setup.length + 1}`, captain: 0 }); draw(); },
  async pick(id) {
    const p = S.draft.pool.find((x) => x.id === Number(id)), team = teamName(S.draft.clock);
    seek = "";
    try { await act("pick", { id: p.id, number: S.draft.number }, `${p.name} goes to ${team}`); } catch (x) { S = await send("state"); draw(); throw x; }
  },
  random: () => acts.pick(S.draft.pool[Math.floor(Math.random() * S.draft.pool.length)].id),
  step: (s) => act("draft", { step: s }, { undo: "Pick undone", finish: "Teams are set", reopen: "The draft is open again" }[s]),
  redo: () => ask("Start the draft over?", "<p>This erases every pick. Captains stay the same.</p>", "Erase and start over", () => act("draft", { step: "reset" }, "Draft cleared")),
  goal: () => act("settings", { goal: Math.round(cost()) }, "Season goal updated"),
  addcost: () => { plan.costs.push(["New cost", 0]); draw(); },
  rmcost: (i) => { plan.costs.splice(Number(i), 1); draw(); },
  async nudge() {
    const need = S.settings.eligible, who = S.roster.filter((p) => p.approved && p.paid < need);
    if (!who.length) return toast("Nobody owes right now");
    const msg = `League dues reminder. You need ${usd(need)} in to play:\n${who.map((p) => `${p.name}: ${usd(need - p.paid)} to go`).join("\n")}`;
    try { await navigator.clipboard.writeText(msg); toast(`Copied, ${count(who.length, "name")}`); } catch { ask("Copy this reminder", `<textarea id="d-msg" rows="9" readonly>${esc(msg)}</textarea>`, "Done", async () => {}); }
  },
};

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-do]");
  if (!b) return;
  try { await acts[b.dataset.do](b.dataset.id); } catch (x) { toast(x.message); }
});

document.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = Object.fromEntries(new FormData(e.target)), err = e.target.querySelector(".err"), btn = e.target.querySelector("button:not([type=button])");
  btn.disabled = true;
  try {
    if (e.target.id === "give") {
      if (!f.anonymous && !f.name.trim()) throw new Error("Add your name, or keep it off the page.");
      amount = 25;
      await act("donate", { amount: Number(f.amount), name: f.name, note: f.note, anonymous: !!f.anonymous }, `Thank you. ${usd(Number(f.amount))} added to the season`);
      if (S.demo) location.hash = "home";
    } else { await onsave(f); $("#dlg").close(); }
  } catch (x) { err.textContent = x.message; } finally { btn.disabled = false; }
});

document.addEventListener("input", (e) => {
  const d = e.target.dataset;
  if (d.plan) plan[d.plan] = Number(e.target.value);
  if (d.cn) plan.costs[d.cn][0] = e.target.value;
  if (d.cc) plan.costs[d.cc][1] = Math.max(0, Number(e.target.value) || 0);
  if (d.plan || d.cc) calc();
  if (d.tname) setup[d.tname].name = e.target.value;
  if (d.tcap) setup[d.tcap].captain = Number(e.target.value);
  if (e.target.id === "r-find") { find = e.target.value; draw(); }
  if (e.target.id === "d-seek") { seek = e.target.value; draw(); }
});
document.addEventListener("change", (e) => {
  if (e.target.id === "r-show") { show = e.target.value; draw(); }
  if (e.target.id === "as") act("view_as", { role: e.target.value });
});
window.addEventListener("hashchange", () => { if (S) { draw(); scrollTo(0, 0); } });

// On draft night everyone watches from their own phone, so check for new picks
setInterval(async () => {
  if (window.DemoServer || !S || tab() !== "draft" || setup || $("#dlg").open || document.hidden) return;
  const mark = calls;
  try {
    const next = await send("state");
    if (mark === calls && JSON.stringify(next) !== JSON.stringify(S)) { S = next; draw(); }
  } catch { /* try again next time */ }
}, 3000);

async function start(saved) {
  if (saved?.plan) { plan = saved.plan; window.DemoServer?.restore(saved.db); }
  try {
    S = await send("state");
    draw();
    if (new URLSearchParams(location.search).get("paid")) { toast("Payment received. Thank you."); history.replaceState(null, "", "/#home"); }
  } catch { $("#main").innerHTML = `<p class="wrap">The league page didn't load. Refresh to try again.</p>`; }
}
const hot = window.claude?.hot;
hot?.snapshot?.(() => ({ plan, db: window.DemoServer?.dump() }));
if (hot?.ready) hot.ready(start); else start(hot?.data);
}
