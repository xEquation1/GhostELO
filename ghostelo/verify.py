"""Re-run the archive and PGN check with your own contact details."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .api import Client, endpoint
from .model import CLASSES, comparison, parse


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("username")
    parser.add_argument("month", help="YYYY/MM")
    parser.add_argument("--contact", required=True)
    parser.add_argument("--db", type=Path, default=Path("ghostelo.sqlite"))
    args = parser.parse_args()
    client = Client(args.db, args.contact, 10, refresh=True)
    try:
        archive = endpoint(args.username, "/games/archives")
        urls = client.get(archive)["archives"]
        print(len(urls), "months")
        url = endpoint(args.username, "/games/" + args.month)
        if url not in urls:
            raise SystemExit("Month not in archive. Check username and dates.")
        games = client.get(url)["games"]
        for pool in CLASSES:
            prev = None
            counts: Counter[str] = Counter()
            for g in sorted([x for raw in games if (x := parse(raw, pool))], key=lambda x: x.key):
                p = next(p for p in g.players if p.name.lower() == args.username.lower())
                s = g.side(p)
                counts[comparison(s, prev) if prev is not None else "first in sample"] += 1
                prev = s.post
            if counts:
                print(pool, dict(counts), "last", prev)
        client.used.clear()
        client.get(archive)
        print("HTTP statuses, including conditional recheck", client.statuses)
    finally:
        client.close()


if __name__ == "__main__":
    main()
