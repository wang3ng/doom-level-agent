#!/usr/bin/env python3
"""Top-down diagram of the blocked-hall demo: brine rooms plus the sealing wall."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "data" / "layouts" / "brine_pump_station.json"
OUT = ROOT / "data" / "screenshots" / "blocked_hall_diagram.png"

ROOMS_SKIP_LABEL = set()
WALL = (301, 137, 38, 174)  # solid that seals service_choke
PLAYER = (48, 224)
THROAT = (192, 192, 64, 64)


def main() -> None:
    layout = json.loads(LAYOUT.read_text(encoding="utf-8"))
    rooms = list(layout["rooms"])
    rooms.append({"id": "throat", "x": THROAT[0], "y": THROAT[1], "w": THROAT[2], "h": THROAT[3], "role": "corridor"})
    xs = [r["x"] for r in rooms] + [r["x"] + r["w"] for r in rooms]
    ys = [r["y"] for r in rooms] + [r["y"] + r["h"] for r in rooms]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    width, height = 1280, 900
    margin_l, margin_t, margin_r, margin_b = 48, 72, 280, 48
    span_x = max_x - min_x
    span_y = max_y - min_y
    scale = min((width - margin_l - margin_r) / span_x, (height - margin_t - margin_b) / span_y)
    ox = margin_l + ((width - margin_l - margin_r) - span_x * scale) / 2
    oy = margin_t + ((height - margin_t - margin_b) - span_y * scale) / 2

    def px(x: float, y: float) -> tuple[float, float]:
        return ox + (x - min_x) * scale, oy + (max_y - y) * scale

    image = Image.new("RGB", (width, height), "#161616")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
        small = ImageFont.truetype("arial.ttf", 14)
        title = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = small = title = ImageFont.load_default()

    draw.text((48, 22), "blocked_hall", fill="#f2efe6", font=title)
    draw.text((250, 30), "start room looks east into a choke sealed by a solid", fill="#b7b1a4", font=small)

    fills = {
        "start": "#d7c4a1",
        "corridor": "#6e675c",
        "choke": "#4e463d",
        "hub": "#3d4a55",
        "key": "#c6a15a",
        "arena": "#6a3b3b",
        "exit": "#3f5c45",
        "optional": "#3a3a3a",
    }
    for room in rooms:
        x0, y0 = px(room["x"], room["y"] + room["h"])
        x1, y1 = px(room["x"] + room["w"], room["y"])
        role = room.get("role") or "room"
        draw.rectangle([x0, y0, x1, y1], fill=fills.get(role, "#444"), outline="#111")
        if room["id"] == "throat":
            continue
        label = room["id"].replace("_", " ")
        if room["w"] < 160:
            draw.text((x0, y0 - 18), label, fill="#f4f1ea", font=small)
        else:
            draw.text((x0 + 8, y0 + 8), label, fill="#f4f1ea", font=small)

    wx, wy, ww, wh = WALL
    x0, y0 = px(wx, wy + wh)
    x1, y1 = px(wx + ww, wy)
    draw.rectangle([x0, y0, x1, y1], fill="#e23b3b", outline="#ffd0d0")
    draw.text((x1 + 6, (y0 + y1) / 2 - 8), "seal", fill="#ffb4b4", font=small)

    sx, sy = px(*PLAYER)
    draw.polygon([(sx + 16, sy), (sx - 10, sy - 8), (sx - 10, sy + 8)], fill="#7CFF6B")
    draw.text((sx - 10, sy + 12), "start", fill="#7CFF6B", font=small)

    legend = [
        ("#d7c4a1", "start"),
        ("#4e463d", "choke"),
        ("#e23b3b", "sealing wall"),
        ("#3d4a55", "hub (unreachable)"),
        ("#7CFF6B", "player, facing east"),
    ]
    lx, ly = width - 250, 90
    draw.text((lx, ly - 28), "legend", fill="#f2efe6", font=font)
    for i, (color, text) in enumerate(legend):
        y = ly + i * 28
        draw.rectangle([lx, y, lx + 18, y + 18], fill=color)
        draw.text((lx + 26, y), text, fill="#f2efe6", font=small)
    draw.text((48, height - 36), "The red bar is a blocking solid across service_choke. The 9-unit side gaps are narrower than the player.", fill="#b7b1a4", font=small)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
