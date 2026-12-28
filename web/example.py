"""Regenerate the instant preview from the archived case with the browser engine."""

import asyncio
import json
from pathlib import Path

from docs import core
from ghostelo.snapshot import CUTOFF, USER, WINDOW, sample


async def preview():
    records = sample().records

    async def load(url, *_):
        return json.dumps({"body": records[url], "cost": 1})

    core.read_page = load
    core.status = lambda _: None
    return await core.analyze(
        dict(
            user=USER,
            pool="rapid",
            recent=WINDOW,
            until=CUTOFF,
            limit=40,
            extra=5,
            branches=0,
            assumptions={},
            epsilon=1,
        )
    )


if __name__ == "__main__":
    Path("docs/preview.json").write_text(json.dumps(asyncio.run(preview()), separators=(",", ":")))
