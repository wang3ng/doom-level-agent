# Launch the demo

The playable showcase is this directory. Serve **`web/`** as the site root so `styles.css`, `app.js`, and `maps/*.wad` resolve. Serving the repo root breaks those relative paths.

Saved maps already in `maps/`: `demo.wad`, `prompt.wad`, `brine_pump_station.wad`, `nuclear_plant_v0.wad`, `proto_techbase_v1.wad`, `proto_two_rooms.wad`.

## Play a saved map in the browser

From the repo root:

```bash
python scripts/fetch_web_player.py
cd web
python -m http.server 8765
```

Open http://127.0.0.1:8765/ , go to **Play a level**, pick a map, and **Launch**. Click the game view for mouse look (WASD move, click fire).

`fetch_web_player.py` downloads GZDoom WASM and Freedoom into `web/player/`. Those files are gitignored, so a fresh clone needs that step once. This static server cannot run **Generate & play**.

## Generate a map from a prompt

From the repo root (the server still publishes `web/`):

```bash
python scripts/fetch_web_player.py
python scripts/serve_showcase.py
```

Open http://127.0.0.1:8765/ , type a brief, and use **Generate & play**. That calls `POST /api/generate`, writes `web/maps/prompt.wad`, and launches it. Generation needs the Python grader on this machine. A local LoRA under `data/train/graph/` is optional; without it the script uses its built-in backup layout.

## Play the same PWAD in UZDoom

`Doom2.wad` is not in the repo. Put your IWAD at the repo root and UZDoom at `doom/uzdoom.exe`, then from the repo root:

```bash
python scripts/play_level.py --file web/maps/demo.wad
```

Freedoom works the same way:

```bash
gzdoom -iwad path/to/freedoom2.wad -file web/maps/demo.wad
```
