#!/usr/bin/env python3
"""Run critic, generator, and holdout in separate processes. Resume the first unfinished phase."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "train" / "graph"
STATE = OUT / "watch_state.json"
STUDENT = "Qwen/Qwen3-0.6B"
PHASES = ("teacher", "critic", "generator", "holdout", "round2_sample", "round2_critic", "round2_generator")
CRITIC_STEPS = 40
GEN_STEPS = 60


def second_round_allowed(report: dict | None) -> bool:
    """4 of 8 graphs must parse and 2 must be hull-playable. Zero parses never starts a round."""
    rows = (report or {}).get("rows") or []
    if len(rows) < 8:
        return False
    parsed = sum(1 for row in rows if row.get("parsed"))
    playable = sum(1 for row in rows if row.get("playable_ok"))
    if parsed == 0:
        return False
    return parsed >= 4 and playable >= 2


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _load() -> dict:
    if not STATE.exists():
        return {"pid": None, "running": False, "phases": {}}
    return json.loads(STATE.read_text(encoding="utf-8"))


def _save(state: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _last_line(path: Path) -> str | None:
    if not path.exists():
        return None
    lines = [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()]
    return lines[-1] if lines else None


def _oom(text: str | None) -> bool:
    low = (text or "").lower()
    return "out of memory" in low or "cuda error" in low


def _run(cmd: list[str], log: Path) -> tuple[int, str | None]:
    log.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["HF_HUB_DISABLE_XET"] = "1"
    with log.open("w", encoding="utf-8") as fh:
        proc = subprocess.run(cmd, cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT, env=env)
    err = _last_line(log)
    return proc.returncode, err if proc.returncode else None


def _fit(kind: str, steps: int, max_length: int) -> tuple[int, str | None]:
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "fit_phase.py"),
        "--kind",
        kind,
        "--steps",
        str(steps),
        "--max-length",
        str(max_length),
        "--model",
        STUDENT,
        "--out",
        str(OUT),
    ]
    code, err = _run(cmd, OUT / f"{kind}_{max_length}.log")
    if code != 0 and _oom(err) and max_length != 512:
        code2, err2 = _fit(kind, steps, 512)
        if code2 == 0:
            return 0, f"retried at 512 after: {err}"
        return code2, err2
    return code, err


def _teacher() -> tuple[int, str | None]:
    labeled = OUT / "labeled.jsonl"
    if labeled.exists() and labeled.stat().st_size > 0:
        return 0, "skipped: labels on disk"
    code, err = _run(
        [sys.executable, str(ROOT / "scripts" / "overnight_train.py"), "--out", str(OUT), "--skip-fit", "--student-model", STUDENT],
        OUT / "teacher.log",
    )
    text = (err or "").lower()
    if code != 0 and any(token in text for token in ("ssh", "ollama", "connection", "timed out", "refused")):
        return 0, f"skipped: {err}"
    return code, err


def _holdout() -> tuple[int, str | None]:
    return _run(
        [
            sys.executable,
            str(ROOT / "scripts" / "generate_level.py"),
            "--holdout",
            "--model",
            str(OUT / "generator"),
            "--report",
            str(OUT / "holdout_report.json"),
        ],
        OUT / "holdout.log",
    )


def _sample() -> tuple[int, str | None]:
    return _run(
        [sys.executable, str(ROOT / "scripts" / "overnight_train.py"), "--phase", "sample-student", "--out", str(OUT), "--student-model", STUDENT],
        OUT / "round2_sample.log",
    )


def _phase(name: str, report: dict | None) -> tuple[int, str | None]:
    if name == "teacher":
        return _teacher()
    if name == "critic":
        return _fit("critic", CRITIC_STEPS, 768)
    if name == "generator":
        return _fit("generator", GEN_STEPS, 768)
    if name == "holdout":
        return _holdout()
    if name == "round2_sample":
        if not second_round_allowed(report):
            parsed = sum(1 for row in (report or {}).get("rows") or [] if row.get("parsed"))
            playable = sum(1 for row in (report or {}).get("rows") or [] if row.get("playable_ok"))
            return 0, f"gated: parsed {parsed}/8 playable {playable}/8"
        return _sample()
    if name == "round2_critic":
        return _fit("critic", CRITIC_STEPS, 768)
    if name == "round2_generator":
        return _fit("generator", GEN_STEPS, 768)
    return 2, f"unknown phase {name}"


def main() -> int:
    state = _load()
    if state.get("running") and _alive(state.get("pid")):
        print(f"already running pid {state.get('pid')}", flush=True)
        return 0
    state["pid"] = os.getpid()
    state["running"] = True
    state.setdefault("phases", {})
    _save(state)
    code = 0
    try:
        report = None
        report_path = OUT / "holdout_report.json"
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding="utf-8"))
        gated = False
        for name in PHASES:
            done = state["phases"].get(name) or {}
            if done.get("exit_code") == 0:
                if name == "round2_sample" and str(done.get("error") or "").startswith("gated"):
                    gated = True
                continue
            if gated and name.startswith("round2_"):
                state["phases"][name] = {"phase": name, "exit_code": 0, "error": "gated"}
                _save(state)
                continue
            print(f"phase {name}", flush=True)
            phase_code, err = _phase(name, report)
            state["phases"][name] = {"phase": name, "exit_code": phase_code, "error": err}
            _save(state)
            print(f"phase {name} exit {phase_code} {err or ''}", flush=True)
            if name == "holdout" and report_path.exists():
                report = json.loads(report_path.read_text(encoding="utf-8"))
            if name == "round2_sample" and phase_code == 0 and err and err.startswith("gated"):
                gated = True
            if phase_code != 0:
                code = phase_code
                break
    finally:
        state["running"] = False
        state["pid"] = None
        _save(state)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
