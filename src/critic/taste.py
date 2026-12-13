"""Player-experience critic: fun, intrigue, story, design, art.

Maps Cacoward / Wadazine / idgames comments onto those five axes and
blends them with WAD geometry heuristics. This is taste, not the hull gate.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from critic.community import load_gold
from train.comments import critic_target, tag_pillars
from train.community_harvest import load_community_reviews
from train.idgames import Review, load_fixture_files
from train.verified import ROOT

MIN_NEIGHBOR_SIM = 0.12

TASTE = ("fun", "intrigue", "story", "design", "art")

# Online critic pillars → player-facing axes
PILLAR_TO_TASTE = {
    "pacing": "fun",
    "mechanics": "intrigue",
    "narrative": "story",
    "navigation": "design",
    "affordances": "art",
}

HEADLINE_W = {
    "fun": 0.25,
    "intrigue": 0.20,
    "story": 0.15,
    "design": 0.20,
    "art": 0.20,
}

TASTE_TERMS: dict[str, tuple[str, ...]] = {
    "fun": (
        "fun",
        "enjoy",
        "exciting",
        "gameplay",
        "combat",
        "action",
        "boring",
        "slaughter",
        "ammo",
        "weapon",
        "hard",
        "easy",
    ),
    "intrigue": (
        "secret",
        "puzzle",
        "switch",
        "mystery",
        "explore",
        "non-linear",
        "clever",
        "surprise",
        "key",
        "lock",
        "hub",
        "optional",
    ),
    "story": (
        "story",
        "atmosphere",
        "theme",
        "mood",
        "narrative",
        "lore",
        "place",
        "world",
        "feel",
        "old-school",
    ),
    "design": (
        "layout",
        "hub",
        "navigation",
        "flow",
        "architecture",
        "landmark",
        "cramped",
        "maze",
        "rectangular",
        "path",
        "exit",
    ),
    "art": (
        "texture",
        "lighting",
        "look",
        "ugly",
        "detail",
        "visual",
        "pretty",
        "beautiful",
        "sky",
        "theming",
        "light",
    ),
}

WAD_TASTE_SYSTEM = """You write NOTES and extra feedback for a Doom WAD. You do NOT own the headline.
Axes: fun, intrigue, story, design, art.
The calibrated score is computed elsewhere (comments + geometry + kNN). Ignore any urge to set overall.
Output ONLY JSON:
{
  "taste": {
    "fun": {"notes": "..."},
    "intrigue": {"notes": "..."},
    "story": {"notes": "..."},
    "design": {"notes": "..."},
    "art": {"notes": "..."}
  },
  "feedback": [{"axis": "...", "severity": "major|moderate|polish", "evidence": "geometry fact with a number", "fix": "layout rule"}]
}
Cite THIS map's sector/monster/texture/path counts in every note and evidence line.
At most 3 extra feedback items. Do not copy another WAD's title (no Osterity).
No markdown fences.
"""


def _clamp(x: float, lo: float = 0.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, x))


def pillars_to_taste(pillars: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {
        dim: {"score": None, "notes": ""} for dim in TASTE
    }
    for pillar, dim in PILLAR_TO_TASTE.items():
        cell = (pillars or {}).get(pillar) or {}
        score = cell.get("score")
        out[dim] = {
            "score": None if score is None else _clamp(float(score)),
            "notes": cell.get("notes") or "",
        }
    return out


def taste_from_text(text: str, *, vote: float | None = None) -> dict[str, dict[str, Any]]:
    """Label a player comment onto fun / intrigue / story / design / art."""
    blob = text.lower()
    from train.comments import _polarity

    polarity = _polarity(text)
    if vote is None:
        if polarity > 0:
            vote = 4.0
        elif polarity < 0:
            vote = 2.0
        else:
            vote = 3.0
    out: dict[str, dict[str, Any]] = {}
    for dim, terms in TASTE_TERMS.items():
        hits = sum(1 for t in terms if t in blob)
        if not hits:
            out[dim] = {"score": None, "notes": ""}
            continue
        score = float(vote) * 0.7 + 3.0 * 0.3
        if polarity < 0:
            score = min(score, float(vote))
        out[dim] = {
            "score": round(_clamp(score), 3),
            "notes": text[:180],
        }
    return out


def wad_completeness(feats: dict[str, Any]) -> dict[str, Any]:
    """How finished a WAD is — full maps score high; short hub-and-exit maps do not.

    Size, combat, population, art variety, and a real path matter more than
    merely having a key and an exit (our generated maps already have those).
    """
    n_sec = int(feats.get("n_sectors") or 0)
    n_things = int(feats.get("n_things") or 0)
    n_mon = int(feats.get("n_monsters") or 0)
    n_wep = int(feats.get("n_weapons") or 0)
    n_keys = int(feats.get("n_keys") or 0)
    walls = int(feats.get("n_unique_walls") or 0)
    flats = int(feats.get("n_unique_flats") or 0)
    light_span = float(feats.get("light_span") or 0)
    height = float(feats.get("height_span") or 0)
    two = float(feats.get("two_sided_frac") or 0)
    path_len = int(feats.get("path_length") or 0)
    reached = float(feats.get("reached_exit") or 0)
    n_exits = int(feats.get("n_exits") or 0)

    size = min(1.0, n_sec / 50.0)
    pop = min(1.0, n_things / 90.0)
    combat = min(1.0, n_mon / 28.0) * 0.7 + min(1.0, n_wep / 2.0) * 0.3
    art = min(1.0, walls / 12.0) * 0.45 + min(1.0, flats / 8.0) * 0.2 + min(
        1.0, light_span / 90.0
    ) * 0.2 + min(1.0, height / 96.0) * 0.15
    if path_len > 0:
        path = min(1.0, path_len / 8.0)
    else:
        path = 0.45 if n_sec >= 20 else 0.2 if n_sec >= 10 else 0.08
    shape = min(1.0, two / 0.32) if two else 0.0
    finish = 1.0 if reached or n_exits else 0.0
    progression = 1.0 if n_keys and (finish or n_sec >= 20) else (0.45 if n_keys or n_exits else 0.0)

    checks = {
        "size": round(size, 3),
        "population": round(pop, 3),
        "combat": round(combat, 3),
        "art": round(art, 3),
        "path": round(path, 3),
        "shape": round(shape, 3),
        "finishable": round(finish, 3),
        "progression": round(progression, 3),
    }
    # Fullness is the "complete level" signal — not just exit+key.
    score = (
        0.34 * size
        + 0.24 * combat
        + 0.14 * pop
        + 0.14 * art
        + 0.08 * path
        + 0.06 * shape
    )
    if score >= 0.70:
        label = "full"
    elif score >= 0.50:
        label = "complete"
    elif score >= 0.30:
        label = "straightforward"
    else:
        label = "stub"
    return {
        "score": round(_clamp(score, 0.0, 1.0), 3),
        "label": label,
        "checks": checks,
        "finishable": bool(finish),
        "progression": round(progression, 3),
    }


def _scale_by_fullness(score: float, fullness: float, *, floor: float = 2.7) -> float:
    """Teacher scores only lift as far as the WAD is a full level."""
    t = 0.12 + 0.88 * max(0.0, min(1.0, fullness))
    return floor + (float(score) - floor) * t


def wad_taste_heuristics(feats: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Geometry prior. Full finished maps can reach ~4.8; stubs stay ~2.5–3.2."""
    n_sec = int(feats.get("n_sectors") or 0)
    n_mon = int(feats.get("n_monsters") or 0)
    n_wep = int(feats.get("n_weapons") or 0)
    n_keys = int(feats.get("n_keys") or 0)
    n_sec_secret = int(feats.get("n_secrets") or 0)
    walls = int(feats.get("n_unique_walls") or 0)
    flats = int(feats.get("n_unique_flats") or 0)
    light_span = float(feats.get("light_span") or 0)
    height = float(feats.get("height_span") or 0)
    two = float(feats.get("two_sided_frac") or 0)
    path_len = int(feats.get("path_length") or 0)
    branch = float(feats.get("avg_branching") or 0)
    reached = float(feats.get("reached_exit") or 0)
    locks = int(feats.get("n_locked_specials") or feats.get("n_locks_path") or 0)
    full = wad_completeness(feats)
    fullness = full["score"]
    cap = 2.6 + 2.4 * fullness  # stub ~2.6, full map 5.0

    fun = 2.2 + 1.7 * fullness
    fun += 0.25 if n_wep >= 1 else -0.3
    fun += 0.2 if n_mon >= 20 else 0.0
    fun -= 0.45 if n_sec <= 6 else 0.0

    intrigue = 2.1 + 1.5 * fullness
    intrigue += 0.45 if n_keys else 0.0
    intrigue += 0.25 if locks else 0.0
    intrigue += 0.3 if n_sec_secret else 0.0
    intrigue += 0.2 if branch >= 2 else 0.0
    intrigue -= 0.35 if n_sec <= 6 else 0.0

    story = 2.2 + 1.5 * fullness
    story += 0.3 if walls >= 8 else 0.0
    story += 0.2 if height >= 64 else 0.0

    design = 2.1 + 1.8 * fullness
    if n_sec >= 40:
        design += 0.35
    elif n_sec <= 6:
        design -= 0.5
    design += 0.2 if two >= 0.28 else 0.0
    design += 0.2 if reached else -0.25

    art = 2.15 + 1.55 * fullness
    art += 0.25 if walls >= 10 else (-0.25 if walls <= 2 else 0.0)
    art += 0.2 if light_span >= 80 else 0.0
    art += 0.15 if flats >= 6 else 0.0

    notes = {
        "fun": f"{n_mon} monsters, {n_wep} weapons, path {path_len} ({full['label']})",
        "intrigue": f"{n_keys} keys, {n_sec_secret} secrets, {locks} locks",
        "story": f"{walls} wall textures, height span {height:.0f}",
        "design": f"{n_sec} sectors, two-sided {two:.2f}, exit={bool(reached)}",
        "art": f"{walls} walls / {flats} flats, light span {light_span:.0f}",
    }
    scores = {
        "fun": fun,
        "intrigue": intrigue,
        "story": story,
        "design": design,
        "art": art,
    }
    return {
        dim: {
            "score": round(_clamp(scores[dim], 1.0, cap), 3),
            "notes": notes[dim],
            "method": "wad-heuristic",
        }
        for dim in TASTE
    }


def _card_from_comment(
    *,
    rec_id: str,
    source: str,
    title: str,
    excerpt: str,
    tags: list[str],
    text: str,
    vote: float | None,
    split: str,
    lessons: list[str] | None = None,
) -> dict[str, Any]:
    fake = Review(username="player", text=text, vote=vote)
    target = critic_target(fake, None)
    taste = pillars_to_taste(target.get("pillars"))
    extra = taste_from_text(text, vote=vote)
    for dim in TASTE:
        if taste[dim]["score"] is None and extra[dim]["score"] is not None:
            taste[dim] = extra[dim]
    taste = apply_vote_fallback(taste, vote=vote, text=text)
    return {
        "id": rec_id,
        "source": source,
        "split": split,
        "title": title,
        "excerpt": excerpt,
        "tags": tags,
        "taste": taste,
        "lessons": lessons if lessons is not None else (target.get("lessons") or []),
    }


def load_taste_bank(
    *,
    gold: list[dict[str, Any]] | None = None,
    fixtures_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Gold holdout + harvested community comments + idgames fixtures."""
    cards: list[dict[str, Any]] = []
    seen: set[str] = set()
    for g in gold if gold is not None else load_gold():
        cid = str(g.get("id"))
        seen.add(cid)
        cards.append(
            {
                "id": cid,
                "source": g.get("source"),
                "split": g.get("split") or "gold",
                "title": g.get("title"),
                "excerpt": g.get("excerpt") or "",
                "tags": list(g.get("tags") or []),
                "taste": pillars_to_taste(g.get("pillars")),
                "lessons": list(g.get("lessons") or []),
            }
        )
    for row in load_community_reviews():
        cid = str(row["id"])
        if cid in seen:
            continue
        seen.add(cid)
        card = _card_from_comment(
            rec_id=cid,
            source=row["source"],
            title=row["title"],
            excerpt=row.get("excerpt") or row["text"][:240],
            tags=list(row.get("tags") or []),
            text=row["text"],
            vote=row.get("vote"),
            split=row.get("split") or "train",
        )
        if not taste_has_score(card.get("taste")):
            continue
        cards.append(card)
    fixtures_dir = fixtures_dir or (ROOT / "data" / "train" / "fixtures")
    if fixtures_dir.is_dir():
        for rec in load_fixture_files(fixtures_dir):
            for i, rev in enumerate(rec.reviews):
                cid = f"idgames:{rec.filename}:{i}"
                if cid in seen:
                    continue
                seen.add(cid)
                target = critic_target(rev, rec)
                taste = pillars_to_taste(target.get("pillars"))
                text_taste = taste_from_text(rev.text, vote=rev.vote)
                for dim in TASTE:
                    if taste[dim]["score"] is None and text_taste[dim]["score"] is not None:
                        taste[dim] = text_taste[dim]
                taste = apply_vote_fallback(taste, vote=rev.vote, text=rev.text)
                if not taste_has_score(taste):
                    continue
                tags = sorted(set(tag_pillars(rev.text)) | set(tag_pillars(rec.title or "")))
                cards.append(
                    {
                        "id": cid,
                        "source": "idgames",
                        "split": "train",
                        "title": rec.title,
                        "excerpt": rev.text[:240],
                        "tags": tags,
                        "taste": taste,
                        "lessons": target.get("lessons") or [],
                    }
                )
    return cards


def _overlap(query: str, card: dict[str, Any]) -> float:
    q = set(query.replace(",", " ").split())
    g = " ".join(
        [
            str(card.get("title") or ""),
            str(card.get("excerpt") or ""),
            " ".join(card.get("tags") or []),
        ]
    ).lower()
    gt = set(g.replace(",", " ").split())
    if not q or not gt:
        return 0.0
    return len(q & gt) / max(1, len(q | gt))


def _tag_jaccard(query_tags: list[str], card: dict[str, Any]) -> float:
    q = {t.lower() for t in query_tags if t}
    g = {str(t).lower() for t in (card.get("tags") or []) if t}
    if not q or not g:
        return 0.0
    return len(q & g) / max(1, len(q | g))


def _norm_title(value: Any) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum() or ch.isspace()).strip()


def _title_sim(query_title: str, card: dict[str, Any]) -> float:
    """Prefer comments that name this WAD over a tag-bag analog."""
    a = _norm_title(query_title)
    b = _norm_title(card.get("title"))
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.9
    at, bt = set(a.split()), set(b.split())
    if not at or not bt:
        return 0.0
    return len(at & bt) / max(1, len(at | bt))


def rank_taste(
    feats: dict[str, Any],
    *,
    k: int = 6,
    bank: list[dict[str, Any]] | None = None,
) -> list[tuple[float, dict[str, Any]]]:
    """Rank comments against a WAD. Title match beats tag overlap beats word bag."""
    bank = bank if bank is not None else load_taste_bank()
    q = str(feats.get("blob") or "").lower()
    tags = [str(t) for t in (feats.get("tags") or [])]
    extra = " ".join(tags)
    q = (q + " " + extra).strip()
    title = str(feats.get("title") or feats.get("map") or "")
    scored = []
    for c in bank:
        title_hit = _title_sim(title, c)
        bag = 0.55 * _tag_jaccard(tags, c) + 0.45 * _overlap(q, c)
        if title_hit >= 0.7:
            sim = 0.75 * title_hit + 0.25 * bag
        else:
            sim = bag
        scored.append((sim, c))
    scored.sort(key=lambda t: -t[0])
    return scored[:k]


def nearest_taste(
    feats: dict[str, Any],
    *,
    k: int = 4,
    bank: list[dict[str, Any]] | None = None,
    min_sim: float = MIN_NEIGHBOR_SIM,
) -> list[tuple[float, dict[str, Any]]]:
    ranked = rank_taste(feats, k=max(k, 6), bank=bank)
    hits = []
    for s, c in ranked:
        title_hit = _title_sim(str(feats.get("title") or feats.get("map") or ""), c)
        if s >= min_sim or title_hit >= 0.7:
            hits.append((s, c))
        if len(hits) >= k:
            break
    return hits


def _cell_score(block: dict[str, Any] | None, dim: str) -> float | None:
    if not block:
        return None
    cell = block.get(dim) or {}
    if isinstance(cell, dict):
        s = cell.get("score")
    else:
        s = cell
    return None if s is None else float(s)


def blend_taste(
    heuristic: dict[str, dict[str, Any]],
    neighbors: list[tuple[float, dict[str, Any]]],
    *,
    model_taste: dict[str, dict[str, Any]] | None = None,
    llm_taste: dict[str, dict[str, Any]] | None = None,
    completeness: float | None = None,
    query_title: str | None = None,
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for dim in TASTE:
        h = heuristic[dim]["score"]
        analog_vals: list[tuple[float, float]] = []
        title_vals: list[tuple[float, float]] = []
        notes = heuristic[dim].get("notes") or ""
        titled = False
        for sim, card in neighbors:
            cell = (card.get("taste") or {}).get(dim) or {}
            if cell.get("score") is None:
                continue
            pair = (max(sim, 0.05), float(cell["score"]))
            if query_title and _title_sim(query_title, card) >= 0.7:
                title_vals.append(pair)
                titled = True
            else:
                analog_vals.append(pair)
            if cell.get("notes"):
                notes = str(cell["notes"])[:180]
        def _wavg(vals: list[tuple[float, float]]) -> float | None:
            if not vals:
                return None
            wsum = sum(s * v for s, v in vals)
            w = sum(s for s, _ in vals)
            return wsum / w if w else None

        tscore = _wavg(title_vals)
        gscore = _wavg(analog_vals)
        mscore = _cell_score(model_taste, dim)
        lscore = _cell_score(llm_taste, dim)
        fullness = 0.55 if completeness is None else float(completeness)
        if gscore is not None:
            gscore = _scale_by_fullness(gscore, fullness)
        if mscore is not None:
            mscore = _scale_by_fullness(mscore, fullness)
        if lscore is not None:
            lscore = _scale_by_fullness(lscore, fullness)
        # Analog comments cannot drag a finished map. Title-matched comments can:
        # they are about THIS WAD (e.g. Trouble on Titan).
        if fullness >= 0.70 and not titled:
            if gscore is not None:
                gscore = max(gscore, h)
            if mscore is not None:
                mscore = max(mscore, h)
            if lscore is not None:
                lscore = max(lscore, h)
        if lscore is not None and (llm_taste or {}).get(dim, {}).get("notes"):
            notes = str(llm_taste[dim]["notes"])[:180]
        parts: list[tuple[float, float, str]] = []
        if tscore is not None:
            # Comments about this WAD outrank analog kNN, even on a full map.
            parts = [(0.25, h, "heuristic"), (0.50, tscore, "title-comments")]
            if gscore is not None:
                parts.append((0.15, gscore, "comments"))
            if mscore is not None:
                parts.append((0.10, mscore, "knn"))
        elif lscore is not None:
            # Qwen notes may exist; scores stay comments+geometry unless explicitly passed.
            parts.append((0.20, lscore, "qwen"))
            if gscore is not None:
                parts.append((0.40, gscore, "comments"))
            if mscore is not None:
                parts.append((0.20, mscore, "knn"))
            parts.append((0.20, h, "heuristic"))
        elif gscore is not None and mscore is not None:
            parts = [(0.30, h, "heuristic"), (0.45, gscore, "comments"), (0.25, mscore, "knn")]
        elif gscore is not None:
            parts = [(0.40, h, "heuristic"), (0.60, gscore, "comments")]
        elif mscore is not None:
            parts = [(0.50, h, "heuristic"), (0.50, mscore, "knn")]
        else:
            parts = [(1.0, h, "heuristic")]
        wtot = sum(w for w, _, _ in parts) or 1.0
        score = sum(w * v for w, v, _ in parts) / wtot
        out[dim] = {
            "score": round(_clamp(float(score)), 3),
            "notes": notes,
            "method": "+".join(n for _, _, n in parts),
        }
    return out


def taste_has_score(taste: dict[str, dict[str, Any]] | None) -> bool:
    if not taste:
        return False
    return any((taste.get(dim) or {}).get("score") is not None for dim in TASTE)


def apply_vote_fallback(
    taste: dict[str, dict[str, Any]],
    *,
    vote: float | None,
    text: str = "",
) -> dict[str, dict[str, Any]]:
    """If polarity/terms missed every axis, still use the idgames vote.

    Empty JSON must not become verdict=fail — that marked Pirate Doom II praise
    as a fail. Skip the row entirely when there is no vote either.
    """
    if taste_has_score(taste):
        return taste
    if vote is None:
        return taste
    score = round(_clamp(float(vote) * 0.7 + 3.0 * 0.3), 3)
    note = (text or "vote-only; no axis terms in the comment")[:180]
    return {
        dim: {"score": score, "notes": note, "method": "vote-fallback"}
        for dim in TASTE
    }


def overall_taste(taste: dict[str, dict[str, Any]]) -> float:
    acc = 0.0
    wsum = 0.0
    for dim, w in HEADLINE_W.items():
        s = (taste.get(dim) or {}).get("score")
        if s is None:
            continue
        acc += w * float(s)
        wsum += w
    if not wsum:
        return 0.0
    return round(acc / wsum * sum(HEADLINE_W.values()), 3)


def verdict_from_overall(overall: float) -> str:
    if overall >= 3.5:
        return "pass"
    if overall >= 2.4:
        return "weak"
    return "fail"


def lessons_from_neighbors(neighbors: list[tuple[float, dict[str, Any]]], k: int = 6) -> list[str]:
    lessons: list[str] = []
    for _, card in neighbors:
        for lesson in card.get("lessons") or []:
            if lesson not in lessons:
                lessons.append(lesson)
            if len(lessons) >= k:
                return lessons
    return lessons
