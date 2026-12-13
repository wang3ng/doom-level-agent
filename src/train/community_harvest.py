"""Load harvested public player comments (Cacoward / Wadazine / idgames / forums)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from train.idgames import MAX_REVIEW, Review, sanitize_file, FileRecord, scrub, truncate
from train.verified import ROOT

COMMUNITY_PATH = ROOT / "data" / "train" / "community" / "reviews.json"


def load_community_raw(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or COMMUNITY_PATH
    if not p.is_file():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    return list(data.get("reviews") or [])


def sanitize_review(row: dict[str, Any]) -> dict[str, Any]:
    rec = sanitize_file(
        FileRecord(
            title=str(row.get("title") or ""),
            filename=str(row.get("id") or ""),
            author=str(row.get("username") or ""),
            description="",
            url=str(row.get("url") or ""),
            reviews=[
                Review(
                    username=str(row.get("username") or "Anonymous"),
                    text=str(row.get("text") or ""),
                    vote=row.get("vote"),
                )
            ],
        )
    )
    text = rec.reviews[0].text if rec.reviews else ""
    tags = [scrub(t) for t in (row.get("tags") or []) if t]
    return {
        "id": str(row.get("id") or rec.filename),
        "source": str(row.get("source") or "community"),
        "split": str(row.get("split") or "train"),
        "title": rec.title,
        "username": rec.author,
        "vote": rec.reviews[0].vote if rec.reviews else row.get("vote"),
        "url": rec.url,
        "tags": tags,
        "text": truncate(text, MAX_REVIEW),
        "excerpt": truncate(text, 240),
    }


def load_community_reviews(path: Path | None = None) -> list[dict[str, Any]]:
    out = []
    for row in load_community_raw(path):
        clean = sanitize_review(row)
        if clean["text"]:
            out.append(clean)
    return out


