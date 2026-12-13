# Launch the demo

Anyone with this repository can play the saved maps in a browser. You need Python 3.10 or newer and a network connection for the one-time engine download. You do not need `Doom2.wad`, a GPU, an API key, or the trained LoRA.

The playable page is this directory. The six PWADs are already in `maps/`: `demo.wad`, `prompt.wad`, `brine_pump_station.wad`, `nuclear_plant_v0.wad`, `proto_techbase_v1.wad`, `proto_two_rooms.wad`.

The GZDoom WASM player and Freedoom are not in git. `scripts/fetch_web_player.py` downloads them from public GitHub into `web/player/`.

## Play a saved map

From the repository root:

```bash
python scripts/fetch_web_player.py
python web/serve.py
```

Open http://127.0.0.1:8765/ . Scroll to **Play a level**, pick a map, and press **Launch**. Click the game view, then use WASD to move and the mouse button to fire.

`web/serve.py` serves this directory and sends the cross-origin isolation headers the WASM player requires (`Cross-Origin-Opener-Policy: same-origin` and `Cross-Origin-Embedder-Policy: credentialless`), plus `Content-Type: application/wasm`. Leave that process running while you play. Stop it with Ctrl+C.

If the page says the browser engine is missing, the fetch did not finish. Run `python scripts/fetch_web_player.py` again from the repository root and reload.

Fetch once per machine. Later sessions only need `python web/serve.py`.

## Generate a map from a prompt

This step needs the Python grader (`pip install -r requirements.txt` from the repository root). It still does not need the LoRA weights.

```bash
python scripts/fetch_web_player.py
python scripts/serve_showcase.py
```

Open the same URL, type a brief, and press **Generate & play**. The server writes `maps/prompt.wad` and launches it. `serve_showcase.py` sends the same isolation headers as `web/serve.py`.

## Play a PWAD in a desktop port

`Doom2.wad` is not in the repository. With UZDoom at `doom/uzdoom.exe` and your IWAD at the repo root:

```bash
python scripts/play_level.py --file web/maps/demo.wad
```

Freedoom, after the fetch above, is at `web/player/wad/freedoom2.wad`:

```bash
gzdoom -iwad web/player/wad/freedoom2.wad -file web/maps/demo.wad
```
