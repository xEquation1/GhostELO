"""Appended to the generated standalone engine. The worker injects read_page and status."""

from dataclasses import asdict


class BrowserSource:
    def __init__(self, limit, memory=None, offline=False):
        self.budget = Budget(limit)
        self.aliases = {}
        self.memory = memory
        self.offline = offline
        self.errors = {}
        self.hits = 0
        self.pause = ""

    async def get(self, url):
        if not URL.fullmatch(url):
            raise Gap("Unexpected archive URL")
        if url in self.errors:
            raise Gap(self.errors[url])
        if self.memory:
            return self.memory.get(url)
        response = json.loads(
            await read_page(
                url,
                self.budget.limit - self.budget.used,
                self.offline,
                bool(self.pause),
            )
        )
        self.budget.used += response["cost"]
        self.hits += int(not response["cost"] and "body" in response)
        if "pause" in response:
            self.pause = response["pause"]
        if "stop" in response:
            raise Exhausted(self.pause or response["stop"])
        if "error" in response:
            self.errors[url] = response["error"]
            raise Gap(response["error"])
        return response["body"]


def case_source(cfg, offline=False):
    limit = cfg["limit"]
    if cfg.get("synthetic"):
        world = known_world()
        cfg.update(
            user="Ada",
            until=T0 + 240,
            pool="rapid",
            assumptions=world.initial,
            recent=None,
        )
        src = BrowserSource(limit, world.source(limit))
        src.budget = src.memory.budget
    else:
        src = BrowserSource(limit, offline=offline)
    return History(src, cfg["pool"], cfg["until"], cfg["assumptions"])


def game_row(g, changes, priors):
    row = {"url": g.url, "time": g.end}
    for name, side in (("w", g.white), ("b", g.black)):
        p = side.player
        c = changes.get(p)
        row[name] = dict(
            name=p.name,
            post=side.post,
            pre=c.pre if c else None,
            pgn=side.pgn,
            tag=comparison(side, c.pre if c else None),
            prior=priors.get(p),
        )
    return row


def serialize(h, s, f, b, personal, back_error):
    log = []
    for x in f.steps:
        row = game_row(x.game, x.changes, x.priors)
        row.update(
            home=x.home,
            moves=[
                dict(
                    sender=m.sender.name,
                    recipient=m.recipient.name,
                    sent=m.sent,
                    burn=m.burned,
                    lost=m.unresolved,
                    reason=m.reason,
                )
                for m in x.moves
            ],
        )
        log.append(row)

    def parts(items):
        return [
            dict(
                kind=p.kind,
                owner=p.owner.name,
                value=p.amount,
                path=[g.url for g in p.path],
                reason=p.reason,
            )
            for p in items
        ]

    back = None
    if b:
        audit = {}
        for e in b.audit.values():
            g = e.game
            if g.url not in audit:
                audit[g.url] = game_row(g, {}, {})
            p = e.player
            side = audit[g.url]["w" if p == g.white.player else "b"]
            side.update(
                pre=e.change.pre,
                prior=e.earlier.url if e.earlier else "",
                tag=comparison(g.side(p), e.change.pre),
            )
        back = dict(
            current=b.current,
            latest=b.latest.end,
            expanded=len(b.expanded),
            stopped=b.stopped,
            direct=parts(b.direct),
            origins=parts(b.origins),
            audit=audit,
        )
    return dict(
        user=s.root.name,
        pool=h.pool,
        opening=s.rating,
        anchor=s.after,
        assumed=s.assumed,
        until=h.until,
        reached=f.reached,
        stopped=f.stopped,
        log=log,
        held=[[p.name, v, f.ratings[p]] for p, v in f.held.items()],
        burn=f.burned,
        lost=f.unresolved,
        gaps=[[t, p.name, v, why] for t, p, v, why in f.gaps],
        personal=personal,
        back=back,
        backError=back_error,
        requests=f.requests,
        extra=h.source.budget.used - f.requests,
        notes=sorted(h.notes),
        assumptions=sorted(h.used_assumptions),
        hits=h.source.hits,
    )


async def analyze(cfg):
    global active, points
    h = case_source(cfg)
    status("Reading your archive")
    s = await h.seed(cfg["user"], cfg["recent"])
    personal = []
    pre = s.rating
    last = s.after[1]
    # The personal history is independent of how far the outward search gets.
    for month in await h.months(s.root.name):
        if month < s.month:
            continue
        for g in await h.page(s.root, month):
            if g.key <= s.after:
                continue
            post = g.side(s.root).post
            h.audit(s.root, g, pre)
            personal.append(game_row(g, {s.root: Change(pre, post)}, {s.root: last}))
            pre, last = post, g.url
    status("Tracing transfers")
    f = await trace(h, s, cfg["epsilon"])
    status("Following donor histories")
    h.source.budget.limit = h.source.budget.used + cfg["extra"]
    back = None
    why = ""
    try:
        back = await ancestry(h, s, cfg["branches"])
    except (Gap, Exhausted) as exc:
        why = str(exc)
    points = retention(f)
    # Extend the continuous cohort from the personal ledger even when network coverage stops.
    for row in personal[len(points) - 1 :]:
        prev = points[-1]
        side = next(row[k] for k in ("w", "b") if row[k]["pre"] is not None)
        c = Change(prev.rating, side["post"])
        points.append(
            Point(
                len(points),
                None,
                c.post,
                c.survival,
                prev.pro * c.survival,
                max(0, prev.fifo - c.loss),
                min(prev.lifo, c.post),
                None,
            )
        )
    active = cfg
    report = serialize(h, s, f, back, personal, why)
    report["curve"] = [[p.rating, p.pro, p.fifo, p.lifo, p.home] for p in points]
    report["half"] = asdict(half_life(points))
    return report


async def compare(grid):
    trials = []
    for eps, cap in grid:
        cfg = dict(active, limit=cap)
        h = case_source(cfg, True)
        item = dict(epsilon=eps, limit=cap)
        try:
            seed = await h.seed(cfg["user"], cfg["recent"])
            f = await trace(h, seed, eps)
            item.update(
                reached=f.as_of,
                stop=f.stopped,
                burn=f.burned,
                lost=f.unresolved,
                holders=len(f.held),
                home=f.held[seed.root],
                games=[x.game.url for x in f.steps],
            )
        except (Exhausted, Gap) as exc:
            item.update(stop=str(exc))
        trials.append(item)
    return trials


async def execute(payload):
    req = json.loads(payload)
    try:
        if req["kind"] == "forecast":
            result = asdict(forecast(points, req["games"], 4000, req["seed"]))
        elif req["kind"] == "study":
            result = await compare(req["grid"])
        else:
            result = await analyze(req)
        return json.dumps(result, allow_nan=False)
    except (Exhausted, Gap, ValueError) as exc:
        return json.dumps(dict(error=str(exc)))
