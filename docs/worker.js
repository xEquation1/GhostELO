// Only public archives travel over the network. Keep the Python heap off the UI thread.
const CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
let runtime, db, preview, used, phase, refresh;
const memory = new Map();
const status = (text) => {
  phase = text;
  postMessage({ status: text });
};
const delay = (ms) => new Promise((done) => setTimeout(done, ms));
function database() {
  return new Promise((resolve) => {
    const req = indexedDB.open("ghostelo-public-v1", 1);
    req.onupgradeneeded = () => req.result.createObjectStore("pages");
    req.onsuccess = () => resolve(req.result);
    req.onerror = req.onblocked = () => resolve(null);
  });
}
async function store(action, ...args) {
  try {
    if (!db) return;
    const req = db
      .transaction("pages", action === "get" ? "readonly" : "readwrite")
      .objectStore("pages")
      [action](...args);
    return await new Promise((resolve) => {
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve();
    });
  } catch {
    return;
  }
}
function lean(body) {
  if (Array.isArray(body.archives)) return { archives: body.archives };
  if (!Array.isArray(body.games)) throw Error("Invalid archive response");
  return {
    games: body.games.map(
      ({ white, black, rules, rated, time_class, end_time, url, pgn }) => ({
        white,
        black,
        rules,
        rated,
        time_class,
        end_time,
        url,
        pgn: (String(pgn).match(/^\[(?:White|Black)Elo .*?\]/gm) || []).join(
          "\n",
        ),
      }),
    ),
  };
}
function savedPages(data) {
  const pages = new Map(),
    base = "https://api.chess.com/pub/player/";
  for (const [user, ids] of Object.entries(data.pages)) {
    const games = ids.map((id) => {
      const g = data.games[id],
        player = (p) => ({
          username: p.player.name,
          uuid: p.player.uid,
          rating: p.post,
        });
      return {
        white: player(g.white),
        black: player(g.black),
        url: g.url,
        end_time: g.end,
        rules: "chess",
        rated: true,
        time_class: "rapid",
        pgn:
          '[WhiteElo "' + g.white.pgn + '"]\n[BlackElo "' + g.black.pgn + '"]',
      };
    });
    pages.set(base + user + "/games/2026/12", { games });
  }
  pages.set(base + "xequation/games/archives", {
    archives: [base + "xequation/games/2026/12"],
  });
  return pages;
}
async function readPage(url, left, offline, paused) {
  let cost = 0;
  const send = (x) => JSON.stringify({ cost, ...x });
  if (preview) {
    if (left < 1) return send({ stop: "Replay page limit reached" });
    cost++;
    return preview.has(url)
      ? send({ body: preview.get(url) })
      : send({ stop: "Outside saved replay" });
  }
  const cached = memory.get(url) || (await store("get", url));
  if (offline) {
    if (left < 1 || !cached)
      return send({ stop: !cached ? "Page not cached" : "Page limit reached" });
    cost++;
    return send({ body: cached.body });
  }
  if (cached && (!refresh || memory.has(url)) && cached.until > Date.now())
    return send({ body: cached.body });
  if (paused || left < 1) return send({ stop: "Request budget reached" });
  const who = url.split("/")[5];
  for (let i = 0; i < 4 && cost < left; i++) {
    cost++;
    used++;
    postMessage({ status: phase + " · " + who + " · request " + used });
    try {
      const response = await fetch(url, {
        credentials: "omit",
        cache: refresh ? "no-cache" : "default",
        signal: AbortSignal.timeout(30000),
      });
      if (response.status === 429 || response.status >= 500) {
        const after = response.headers.get("Retry-After");
        const wait = Math.max(
          2 ** i,
          Number(after) || (Date.parse(after) - Date.now()) / 1000 || 0,
        );
        if (i === 3 || wait > 60 || cost >= left)
          return send({
            pause:
              "Chess.com paused requests (HTTP " +
              response.status +
              "). Retry after " +
              Math.ceil(wait) +
              " seconds.",
            stop: "Rate limit",
          });
        postMessage({
          status: "Waiting " + Math.ceil(wait) + " s before retrying",
        });
        await delay(wait * 1000);
        continue;
      }
      if (!response.ok)
        return send({ error: "HTTP " + response.status + " for " + who });
      const body = lean(await response.json());
      const current = new Date().toISOString().slice(0, 7).replace("-", "/");
      const entry = {
        body,
        until:
          Date.now() +
          (url.endsWith(current) || body.archives ? 300000 : 86400000),
      };
      await store("put", entry, url);
      memory.set(url, entry);
      return send({ body });
    } catch {
      if (cost >= left || i === 3)
        return send({
          pause: "Connection interrupted. Retry to reuse cached archives.",
          stop: "Connection interrupted",
        });
      await delay(1000 * 2 ** i);
    }
  }
  return send({ stop: "Request budget reached" });
}
async function boot() {
  status("Starting Python in your browser");
  importScripts(CDN + "pyodide.js");
  const py = await loadPyodide({ indexURL: CDN });
  const response = await fetch("core.py?v=3");
  if (!response.ok) throw Error("Python ledger could not load");
  py.globals.set("read_page", readPage);
  py.globals.set("status", status);
  py.runPython(await response.text());
  return py;
}
onmessage = async ({ data }) => {
  try {
    if (!db && self.indexedDB) db = await database().catch(() => null);
    if (data.kind === "clear") {
      memory.clear();
      await store("clear");
      postMessage({ kind: "clear" });
      return;
    }
    if (data.kind === "trace") {
      used = 0;
      memory.clear();
      refresh = data.refresh;
      preview = data.saved
        ? savedPages(await (await fetch("rapid.json")).json())
        : null;
    }
    const py = await (runtime ??= boot());
    if (data.kind === "forecast") {
      status("Simulating 4,000 paths");
      await py.loadPackage("numpy");
    }
    py.globals.set("payload", JSON.stringify(data));
    const result = JSON.parse(
      await py.runPythonAsync("await execute(payload)"),
    );
    if (result.error) throw Error(result.error);
    postMessage({ kind: data.kind, result });
  } catch (err) {
    postMessage({ error: String(err.message).split("\n").slice(-3).join(" ") });
  }
};
