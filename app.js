import draw from "./flow.js?v=3";
const $ = (id) => document.getElementById(id),
  value = (id) => $(id).value,
  num = (id) => Number(value(id));
const date = (t) =>
  new Date(t * 1000).toISOString().slice(0, 19).replace("T", " ");
const fmt = (n) =>
  n == null
    ? "—"
    : n > 0 && n < 0.005
      ? "<0.01"
      : n.toLocaleString("en-US", {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        });
const colors = [
  "#06765a",
  "#499e84",
  "#337994",
  "#5766ab",
  "#8579ab",
  "#779546",
  "#ba8749",
  "#65847d",
];
const tabs = [...document.querySelectorAll("nav button")],
  visual = $("visual"),
  below = $("below"),
  filter = $("filter");
let report,
  config,
  worker,
  pending,
  dispose,
  view = 0,
  allRows = [],
  visible = 100,
  loaded = false;
const el = (parent, tag, text = "") => {
  let n = document.createElement(tag);
  n.textContent = text;
  parent.append(n);
  return n;
};
const button = (parent, label, fn) => {
  let b = el(parent, "button", label);
  b.onclick = fn;
  return b;
};
function select(parent, options, fn) {
  const s = el(parent, "select");
  s.setAttribute("aria-label", options.join(" or "));
  for (const o of options) el(s, "option", o);
  s.onchange = () => fn(s.selectedIndex);
  return s;
}
function table(parent, cols, rows) {
  const wrap = el(parent, "div");
  wrap.className = "scroll";
  const t = el(wrap, "table"),
    head = el(el(t, "thead"), "tr"),
    body = el(t, "tbody");
  for (const c of cols) el(head, "th", c);
  for (const row of rows) {
    const tr = el(body, "tr");
    for (const v of row) {
      const td = el(tr, "td");
      if (v instanceof Node) td.append(v);
      else td.textContent = v ?? "—";
    }
  }
}
function link(url, label) {
  if (!url || url.includes("/synthetic-")) return label;
  const a = document.createElement("a");
  a.textContent = label;
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}
function busy(message) {
  $("busy").hidden = !message;
  $("msg").textContent = message || "";
  for (const b of document.querySelectorAll(
    "button:not(#cancel),select,input,textarea",
  ))
    b.disabled = !!message;
}
function reset() {
  worker?.terminate();
  worker = null;
  loaded = false;
  pending = null;
  busy("");
}
function fail(msg) {
  reset();
  $("error").hidden = false;
  $("error").textContent =
    msg +
    (msg.includes("budget")
      ? " before your archive finished loading. Trace again with the cache enabled or raise Forward requests in Settings."
      : "");
}
$("cancel").onclick = () =>
  fail("Stopped. Run the trace again to reuse downloaded pages.");
function job(data, done) {
  if (pending) return;
  $("error").hidden = true;
  busy("Starting Python…");
  if (!worker) {
    worker = new Worker("./worker.js?v=3");
    worker.onerror = () =>
      fail("Could not start the browser worker. Reload the page and retry.");
    worker.onmessage = ({ data }) => {
      if (data.status) return busy(data.status);
      if (data.error) return fail(data.error);
      const next = pending;
      pending = null;
      busy("");
      if (data.kind === "trace") loaded = true;
      next(data.result);
    };
  }
  pending = done;
  worker.postMessage(data);
}
function compute(req, fn) {
  if (loaded) job(req, fn);
  else job(config, () => job(req, fn));
}
$("settings").onclick = () => {
  $("options").hidden = !$("options").hidden;
  $("settings").setAttribute("aria-expanded", String(!$("options").hidden));
};
$("scope").onchange = () => {
  const recent = $("scope").selectedIndex === 1;
  $("first").hidden = recent;
  $("recent").hidden = !recent;
  if (recent && $("options").hidden) $("settings").click();
};
$("until").max = date(Date.now() / 1000).slice(0, 10);
$("clear").onclick = () =>
  job({ kind: "clear" }, () => {
    loaded = false;
    $("clear").textContent = "Cache cleared";
  });
$("search").onsubmit = (e) => {
  e.preventDefault();
  const user = value("user").trim(),
    recent = $("scope").selectedIndex ? num("count") : null;
  const assumptions = Object.create(null);
  for (const line of value("assumptions")
    .split("\n")
    .filter((x) => x.trim())) {
    const match = line.trim().match(/^([\w-]+)\s*=\s*([1-9]\d{0,4})$/);
    if (!match || match[1].toLowerCase() === user.toLowerCase())
      return fail(
        "Use username=rating for other players. Enter your own assumption in the first rating field.",
      );
    assumptions[match[1]] = Number(match[2]);
  }
  if (!recent && num("rating")) assumptions[user] = num("rating");
  let until = Math.floor(Date.now() / 1000);
  if (value("until"))
    until = Math.min(until, Date.parse(value("until") + "T23:59:59Z") / 1000);
  run({
    kind: "trace",
    user,
    pool: value("pool").toLowerCase(),
    recent,
    until,
    assumptions,
    epsilon: num("epsilon"),
    limit: num("limit"),
    extra: num("extra"),
    branches: num("branches"),
    refresh: $("refresh").checked,
  });
};
function run(cfg) {
  job(cfg, (data) => {
    config = { ...cfg, refresh: false };
    render(data);
  });
}
const saved = {
  kind: "trace",
  saved: true,
  user: "xEquation",
  pool: "rapid",
  recent: 10,
  until: 1798405361,
  assumptions: {},
  epsilon: 1,
  limit: 40,
  extra: 5,
  branches: 0,
};
$("sample").onclick = () =>
  run({
    kind: "trace",
    synthetic: true,
    limit: 40,
    extra: 20,
    branches: 20,
    epsilon: 0,
  });
$("replay").onclick = async () => {
  reset();
  $("error").hidden = true;
  try {
    const r = await (await fetch("./preview.json")).json();
    if (!pending) {
      config = saved;
      render(r);
    }
  } catch {
    fail("Could not load the example. You can still trace a player.");
  }
};
function render(r) {
  report = r;
  $("report").hidden = false;
  const home = r.held[0][1],
    away = r.held.slice(1).reduce((a, x) => a + x[1], 0);
  $("context").textContent = [
    config.saved
      ? "Saved replay"
      : config.synthetic
        ? "Synthetic example"
        : "Chess.com",
    r.pool,
    (
      r.personal.length + Number(!r.assumed && !config.recent)
    ).toLocaleString() +
      " " +
      (!r.assumed && !config.recent ? "recorded games" : "personal games"),
  ].join("  /  ");
  $("name").textContent = r.user + "’s point trail";
  $("range").textContent =
    date(r.anchor[0]).slice(0, 10) +
    " – " +
    date(r.until).slice(0, 10) +
    " UTC · " +
    (r.assumed ? "Assumed opening" : "Recorded opening");
  $("score").replaceChildren(r.opening + " ");
  el($("score"), "span", "→");
  $("score").append(" " + r.curve.at(-1)[0]);
  el($("score"), "small", "Rating over selected history");
  $("notice").hidden = !r.stopped && !r.gaps.length;
  $("notice").textContent = r.stopped
    ? "Holder trace paused at " +
      date(r.reached[0]) +
      " UTC. " +
      r.stopped +
      ". The timeline covers all selected games. Rerun with cached archives to go further."
    : "Some holder histories became unavailable. Their balances moved to unresolved.";
  if (r.stopped && !config.saved && !config.synthetic) {
    const resume = button($("notice"), "Continue from cache", () =>
      run(config),
    );
    resume.className = "line";
  }
  $("totals").replaceChildren();
  for (const [k, v] of [
    ["Still with you", home],
    [r.held.length - 1 + " other holders", away],
    ["Burned", r.burn],
    ["Unresolved", r.lost],
  ])
    el(el($("totals"), "div", k), "b", fmt(v));
  const notes = $("notes");
  notes.replaceChildren();
  el(
    notes,
    "p",
    r.log.length +
      " traced games · " +
      r.requests +
      " forward + " +
      r.extra +
      " ancestry " +
      (config.saved || config.synthetic ? "simulated page reads" : "requests") +
      " · " +
      r.hits +
      " cached pages · ε " +
      config.epsilon,
  );
  notes.append(
    link(r.anchor[1], r.assumed ? "Before first game" : "Starting game ↗"),
  );
  for (const [person, n] of r.assumptions)
    el(notes, "p", "Assumed first rating for " + person + " · " + n);
  for (const [t, p, n, why] of r.gaps)
    el(
      notes,
      "p",
      date(t) + " · " + p + " · " + fmt(n) + " unresolved · " + why,
    );
  for (const n of r.notes) el(notes, "p", n);
  show(0);
}
function show(index) {
  view = index;
  tabs.forEach((b, i) => {
    b.classList.toggle("active", i === view);
    b.setAttribute("aria-pressed", String(i === view));
  });
  dispose?.();
  document.querySelector(".frame").replaceChildren();
  for (const n of [visual, below, $("actions"), filter]) n.replaceChildren();
  filter.hidden = true;
  games([]);
  const r = report;
  $("heading").textContent = [
    "Points outside your wallet",
    "Holder network",
    "My ancestry",
    "Rating history",
    "How long until half has left?",
    "Cutoff and request budget",
    "Game log",
  ][view];
  $("hint").textContent = "";
  [flow, network, ancestry, timeline, forecast, study, log][view](r);
}
tabs.forEach((b, i) => (b.onclick = () => show(i)));
function games(rows) {
  allRows = [...rows].reverse();
  visible = 100;
  paint();
}
const sum = (g, k) => g.moves?.reduce((v, m) => v + m[k], 0);
const involves = (g, n) => g.w.name === n || g.b.name === n;
function paint() {
  $("evidence").textContent =
    allRows.length.toLocaleString() +
    (allRows.length === 1 ? " game" : " games");
  $("games").replaceChildren();
  $("more").hidden = visible >= allRows.length;
  $("csv").hidden = !allRows.length;
  if (!allRows.length) return;
  const player = (p) =>
    p.name + "  " + (p.pre == null ? "" : p.pre + " → ") + p.post;
  const tag = (p) => (p.pgn == null ? "—" : p.pgn + " (" + p.tag + ")");
  table(
    $("games"),
    [
      "Game · UTC",
      "White",
      "Black",
      "Sent",
      "Burned",
      "Unresolved",
      "Home",
      "White Elo",
      "Black Elo",
      "White prior",
      "Black prior",
      "Notes",
    ],
    allRows.slice(0, visible).map((g) => [
      link(g.url, date(g.time) + " ↗"),
      player(g.w),
      player(g.b),
      ...["sent", "burn", "lost"].map((k) => fmt(sum(g, k))),
      fmt(g.home),
      tag(g.w),
      tag(g.b),
      ...[g.w, g.b].map((p) =>
        p.prior ? link(p.prior, "Open ↗") : p.pre == null ? "—" : "Assumed",
      ),
      g.moves
        ?.map((m) => m.reason)
        .filter(Boolean)
        .join(", "),
    ]),
  );
}
$("more").onclick = () => {
  visible += 100;
  paint();
};
$("csv").onclick = () => {
  const lines = [
    [
      "UTC",
      "game",
      "white",
      "white_pre",
      "white_post",
      "white_elo",
      "white_prior",
      "black",
      "black_pre",
      "black_post",
      "black_elo",
      "black_prior",
      "sent",
      "burned",
      "unresolved",
      "home",
      "reason",
    ],
    ...allRows.map((g) => [
      date(g.time),
      g.url,
      ...[g.w, g.b].flatMap((p) => [p.name, p.pre, p.post, p.pgn, p.prior]),
      sum(g, "sent"),
      sum(g, "burn"),
      sum(g, "lost"),
      g.home,
      g.moves?.map((m) => m.reason).join(" "),
    ]),
  ];
  const csv = lines
    .map((line) =>
      line
        .map(
          (v) =>
            '"' +
            String(v ?? "")
              .replace(/^[=+@-]/, "'$&")
              .replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = "ghostelo-games.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
};
function options(labels, change) {
  filter.hidden = false;
  filter.replaceChildren();
  for (const s of ["All games", ...labels]) el(filter, "option", s);
  filter.onchange = () => change(filter.selectedIndex ? filter.value : null);
  filter.onchange();
  return (s) => {
    filter.value = s;
    filter.onchange();
  };
}
function ribbons(map, title, heading, change) {
  dispose?.();
  document.querySelector(".frame").replaceChildren();
  const list = [...map].filter((x) => x[1] > 0).sort((a, b) => b[1] - a[1]);
  const names = list.map((x) => x[0]),
    more = names.slice(7);
  if (list.length > 8) {
    list.push(["Other entries", list.splice(7).reduce((a, x) => a + x[1], 0)]);
    names.push("Other entries");
  }
  const pick = options(names, (s) =>
    change(!s ? null : new Set(s === "Other entries" ? more : [s])),
  );
  if (!list.length) {
    el(below, "p", "No transfers in this interval.");
    return;
  }
  dispose = draw({
    parentElement: document,
    data: {
      rows: list.map(([label, amount], i) => ({
        label,
        amount,
        color:
          { Burned: "#b85939", Unresolved: "#b98125", Unexplored: "#b98125" }[
            label
          ] || colors[i],
      })),
      title,
      heading,
    },
    setTriggerValue: (_, s) => pick(s),
  });
}
function flow(r) {
  $("hint").textContent =
    "Select a ribbon to inspect the underlying games. The percentages use the displayed total.";
  function update(full) {
    $("heading").textContent = full
      ? "All opening points"
      : "Points outside your wallet";
    below.replaceChildren();
    const items = new Map(
      r.held.slice(full ? 0 : 1).map(([p, v]) => ["@" + p, v]),
    );
    items.set("Burned", r.burn);
    items.set("Unresolved", r.lost);
    ribbons(items, full ? "Opening" : "Outside", "Destination", (s) =>
      games(
        !s
          ? r.log
          : r.log.filter(
              (g) =>
                s.has("@" + g.w.name) ||
                s.has("@" + g.b.name) ||
                (s.has("Burned") && sum(g, "burn")) ||
                (s.has("Unresolved") && sum(g, "lost")),
            ),
      ),
    );
    el(
      below,
      "p",
      r.opening +
        " opening points = " +
        fmt(r.opening - r.burn - r.lost) +
        " held + " +
        fmt(r.burn) +
        " burned + " +
        fmt(r.lost) +
        " unresolved. Totals are rounded.",
    );
  }
  select($("actions"), ["Outside wallet", "All points"], update);
  update(0);
}
function ancestry(r) {
  const b = r.back;
  if (!b) {
    $("hint").textContent = r.backError || "No current rating available";
    return;
  }
  function update(deep) {
    const parts = deep ? b.origins : b.direct;
    $("hint").textContent =
      b.current +
      " points at " +
      date(b.latest) +
      " UTC · " +
      b.expanded +
      " donor histories expanded. " +
      (b.stopped || "") +
      (config.saved
        ? " The saved replay covers direct donors. Try Practice world for a fully known recursive trace."
        : "");
    const label = (p) =>
      p.kind === "Starting"
        ? p.owner + " · opening"
        : p.kind === "Opponent"
          ? "@" + p.owner
          : p.kind;
    const totals = new Map();
    for (const p of parts)
      totals.set(label(p), (totals.get(label(p)) || 0) + p.value);
    ribbons(totals, "Wallet", "Origin", (s) => {
      below.replaceChildren();
      const items = parts
        .filter((p) => !s || s.has(label(p)))
        .sort((a, b) => b.value - a.value);
      const ids = new Set(items.flatMap((p) => p.path));
      const entries = Object.values(b.audit).sort((a, b) => a.time - b.time);
      const lookup = new Map(entries.map((g) => [g.url, g]));
      table(
        below,
        ["Source", "Player", "Points", "Path from current wallet", "Reason"],
        items.slice(0, 300).map((p) => {
          const trail = document.createElement("span");
          for (const url of p.path) {
            const g = lookup.get(url);
            trail.append(
              link(
                url,
                g ? g.w.name + " / " + g.b.name : url.split("/").at(-1),
              ),
              "  ",
            );
          }
          return [p.kind, p.owner, fmt(p.value), trail, p.reason];
        }),
      );
      if (items.length > 300)
        el(
          below,
          "p",
          "Showing the 300 largest paths. Totals include all " +
            items.length +
            " paths.",
        );
      games(
        !s
          ? entries
          : entries.filter(
              (g) =>
                ids.has(g.url) ||
                items.some(
                  (p) => p.kind === "Starting" && involves(g, p.owner),
                ),
            ),
      );
    });
  }
  select($("actions"), ["Direct sources", "Recursive origins"], update);
  update(0);
}
function network(r) {
  $("hint").textContent =
    "Arrows show gross transfers among the largest holders. Select a player to inspect their games.";
  const sorted = r.held.slice(1).sort((a, b) => b[1] - a[1]),
    people = [r.held[0], ...sorted];
  const pick = options(
    people.map((x) => x[0]),
    (s) => games(s ? r.log.filter((g) => involves(g, s)) : r.log),
  );
  const nodes = new Map([[r.user, [420, 194]]]);
  const others = sorted.slice(0, 10);
  others.forEach(([p], i) => {
    let a = (Math.PI * 2 * i) / others.length;
    nodes.set(p, [420 + 280 * Math.cos(a), 194 + 148 * Math.sin(a)]);
  });
  const svg = canvas(400);
  svg.innerHTML =
    '<defs><marker id="head" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path fill="#599786" d="M0 0L6 3L0 6Z"/></marker></defs>';
  const edges = new Map();
  for (const g of r.log)
    for (const m of g.moves)
      if (m.sent && nodes.has(m.sender) && nodes.has(m.recipient)) {
        const k = m.sender + " " + m.recipient;
        edges.set(k, (edges.get(k) || 0) + m.sent);
      }
  for (const [pair, n] of edges) {
    const [a, b] = pair.split(" "),
      [x, y] = nodes.get(a),
      [u, v] = nodes.get(b),
      d = Math.hypot(u - x, v - y);
    const l = shape(svg, "line", {
      x1: x,
      y1: y,
      x2: u - (22 * (u - x)) / d,
      y2: v - (22 * (v - y)) / d,
      stroke: "#599786",
      "stroke-width": Math.min(5, 1 + Math.sqrt(n)),
      "marker-end": "url(#head)",
    });
    shape(l, "title", {}, a + " → " + b + " · " + fmt(n));
  }
  for (const [p, [x, y]] of nodes) {
    const group = shape(svg, "g", {
      tabindex: 0,
      role: "button",
      cursor: "pointer",
    });
    shape(group, "circle", {
      cx: x,
      cy: y,
      r: p === r.user ? 22 : 14,
      fill: p === r.user ? "#123d34" : colors[0],
    });
    shape(
      group,
      "text",
      {
        x,
        y: y + 36,
        "text-anchor": "middle",
        "font-size": 15,
        fill: "#123d34",
      },
      p.length > 18 ? p.slice(0, 16) + "…" : p,
    );
    group.onclick = () => pick(p);
    group.onkeydown = (e) => {
      if (e.key === "Enter") pick(p);
    };
  }
  table(
    below,
    ["Holder", "Tagged points", "Rating", "Share of wallet"],
    people.map(([p, v, n]) => [
      button(document.createDocumentFragment(), p, () => pick(p)),
      fmt(v),
      n,
      fmt((100 * v) / n) + "%",
    ]),
  );
}
function shape(parent, type, attrs, txt = "") {
  const n = document.createElementNS("http://www.w3.org/2000/svg", type);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  n.textContent = txt;
  parent.append(n);
  return n;
}
function canvas(h) {
  return shape(visual, "svg", { viewBox: "0 0 840 " + h, class: "chart" });
}
function line(data, names, threshold, choose) {
  const svg = canvas(284),
    key = el(visual, "div");
  key.className = "key";
  let min = threshold ?? Infinity,
    max = threshold ?? -Infinity;
  for (const row of data)
    for (const n of row)
      if (n != null) {
        min = Math.min(min, n);
        max = Math.max(max, n);
      }
  if (max === min) max++;
  const x = (j) => 72 + (746 * j) / Math.max(1, data.length - 1),
    y = (n) => 236 - (208 * (n - min)) / (max - min);
  for (let i = 0; i < 5; i++) {
    const n = min + ((max - min) * i) / 4;
    shape(svg, "line", {
      x1: 72,
      y1: y(n),
      x2: 818,
      y2: y(n),
      stroke: "#d9e4dd",
    });
    shape(
      svg,
      "text",
      { x: 62, y: y(n) + 5, "text-anchor": "end", fill: "#526e64" },
      fmt(n),
    );
  }
  if (threshold != null)
    shape(svg, "line", {
      x1: 72,
      x2: 818,
      y1: y(threshold),
      y2: y(threshold),
      stroke: "#c87f33",
      "stroke-dasharray": "6 5",
    });
  names.forEach((name, k) => {
    const color = [colors[0], colors[3], "#bb6c2c", colors[2], colors[5]][k];
    const coords = data
      .map((row, j) => (row[k] == null ? "" : x(j) + "," + y(row[k])))
      .join(" ");
    shape(svg, "polyline", {
      points: coords,
      stroke: color,
      fill: "none",
      "stroke-width": k === 0 ? 3 : 2,
      "stroke-dasharray": k === 2 ? "5 3" : "none",
    });
    el(key, "span", name).style.borderColor = color;
  });
  const marker = shape(svg, "line", {
    x1: 818,
    x2: 818,
    y1: 20,
    y2: 240,
    stroke: "#385c55",
    "stroke-dasharray": "2 3",
  });
  shape(svg, "text", { x: 72, y: 266 }, "Game 0");
  shape(
    svg,
    "text",
    { x: 818, y: 266, "text-anchor": "end" },
    "Game " + (data.length - 1),
  );
  const info = el(visual, "p");
  const move = (j) => {
    marker.setAttribute("x1", x(j));
    marker.setAttribute("x2", x(j));
    info.textContent =
      "Game " +
      j +
      " · " +
      data[j].map((v, i) => names[i] + " " + fmt(v)).join("   /   ");
  };
  const index = (e) =>
    Math.max(
      0,
      Math.min(
        data.length - 1,
        Math.round(
          ((((e.clientX - svg.getBoundingClientRect().left) * 840) /
            svg.clientWidth -
            72) /
            746) *
            (data.length - 1),
        ),
      ),
    );
  move(data.length - 1);
  svg.onpointermove = (e) => move(index(e));
  svg.onclick = (e) => {
    move(index(e));
    choose?.(index(e));
  };
}
function timeline(r) {
  $("hint").textContent =
    "Game 0 is the " +
    (r.assumed ? "assumed prior" : "recorded opening game") +
    ". The timeline covers all selected personal games. Select a point for game evidence. Held points include returns and stop at the forward cutoff.";
  function update(i) {
    visual.replaceChildren();
    line(
      r.curve.map(([n, pro, fifo, lifo, home]) =>
        i ? [pro, fifo, lifo] : [home, n, pro],
      ),
      i ? ["Pro-rata", "FIFO", "LIFO"] : ["Held", "Rating", "Never left"],
      null,
      (j) => games(j ? [r.personal[j - 1]] : r.personal),
    );
    games(r.personal);
  }
  select($("actions"), ["Rating and holdings", "Spending policies"], update);
  update(0);
}
function forecast(r) {
  const h = r.half;
  $("hint").textContent =
    "Observed half-life · " +
    (h.observed ? h.observed + " games" : "not reached") +
    "   /   Fitted half-life · " +
    (h.geometric ? fmt(h.geometric) + " games" : "no decay") +
    ". The dashed line marks half the opening balance.";
  games(r.personal);
  if (!r.personal.length) return;
  const row = el(visual, "div");
  row.className = "row";
  function input(label, v, min, max) {
    const n = el(el(row, "label", label), "input");
    Object.assign(n, { type: "number", min, max, value: v, required: true });
    return n;
  }
  const n = input("Future games", 150, 1, 2000),
    seed = input("Random seed", 42, 0, 2147483647);
  button(row, "Simulate", () => {
    if (!n.reportValidity() || !seed.reportValidity()) return;
    compute({ kind: "forecast", games: +n.value, seed: +seed.value }, (fc) => {
      while (visual.lastChild !== row) visual.lastChild.remove();
      line(
        fc.median.map((v, j) => [v, fc.low[j], fc.high[j]]),
        ["Median", "5th percentile", "95th percentile"],
        r.opening / 2,
      );
      el(
        visual,
        "p",
        "4,000 resampled paths from " +
          r.personal.length +
          " games. Assumes independent, stable loss fractions. This range excludes model uncertainty." +
          (r.personal.length < 30 ? " Small sample." : ""),
      );
    });
  });
  el(
    visual,
    "p",
    "Simulate how many opening points remain continuously held. The games below supply the observed loss fractions.",
  );
}
function study(r) {
  $("hint").textContent =
    "Replay from local pages only. Each distinct page costs one simulated request. Compare results that reach the same date.";
  const row = el(visual, "div");
  row.className = "row";
  function field(text, v) {
    const input = el(el(row, "label", text), "input");
    input.value = v;
    return input;
  }
  const eps = field("Cutoffs", "0, 1, 4, 10"),
    cap = field("Page budgets", "4, 40, 100");
  button(row, "Compare", () => {
    const grid = eps.value
      .split(",")
      .flatMap((e) => cap.value.split(",").map((c) => [Number(e), Number(c)]));
    if (
      grid.length > 24 ||
      grid.some(
        ([a, b]) => !isFinite(a) || a < 0 || !Number.isSafeInteger(b) || b < 1,
      )
    ) {
      below.textContent =
        "Enter up to 24 combinations of nonnegative cutoffs and positive whole page budgets.";
      return;
    }
    compute({ kind: "study", grid }, (trials) => {
      below.replaceChildren();
      table(
        below,
        [
          "Cutoff",
          "Pages",
          "Holders",
          "Home",
          "Burned",
          "Unresolved",
          "Reached",
          "Status",
        ],
        trials.map((t) => [
          button(document.createDocumentFragment(), "ε " + t.epsilon, () => {
            const ids = new Set(t.games);
            games(r.log.filter((g) => ids.has(g.url)));
          }),
          t.limit,
          t.holders,
          fmt(t.home),
          fmt(t.burn),
          fmt(t.lost),
          t.reached,
          t.stop || "Complete",
        ]),
      );
      el(
        below,
        "p",
        "Select a cutoff to see games shared with the active trace.",
      );
    });
  });
}
function log(r) {
  const input = el($("actions"), "input");
  input.placeholder = "Player or game ID";
  let entries = r.log;
  const update = () =>
    games(
      entries.filter((g) =>
        (g.w.name + " " + g.b.name + " " + g.url)
          .toLowerCase()
          .includes(input.value.toLowerCase()),
      ),
    );
  select(
    $("actions"),
    ["Network games", "Personal history", "Ancestry audit"],
    (i) => {
      entries = [
        r.log,
        r.personal,
        Object.values(r.back?.audit || {}).sort((a, b) => a.time - b.time),
      ][i];
      update();
    },
  );
  $("hint").textContent =
    "Each row links to the game. Scroll sideways for previous ratings and PGN comparisons. Missing priors appear as a single post rating.";
  input.oninput = update;
  update();
}
$("replay").click();
