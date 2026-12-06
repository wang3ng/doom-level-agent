#!/usr/bin/env python3
"""Index harvested community comments into the wad-taste bank.

Live Doomworld HTTP is Cloudflare-gated here; reviews.json was filled via Exa
from public Cacoward / Wadazine / idgames / forum pages. This script validates
and prints counts. Re-run after editing data/train/community/reviews.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from train.community_harvest import load_community_reviews  # noqa: E402


def main() -> int:
    rows = load_community_reviews()
    sources: dict[str, int] = {}
    votes = []
    for r in rows:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
        if r.get("vote") is not None:
            votes.append(int(r["vote"]))
    blob = json.dumps(rows).lower()
    if "@" in blob and "[redacted]" not in blob and "mapper@" in blob:
        print("email leaked", file=sys.stderr)
        return 1
    payload = {
        "n": len(rows),
        "by_source": sources,
        "mean_vote": round(sum(votes) / len(votes), 2) if votes else None,
        "path": "data/train/community/reviews.json",
    }
    print(json.dumps(payload, indent=2))
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
