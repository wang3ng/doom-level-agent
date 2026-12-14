const ROLE_FILL = {
  start: "#d9efe0",
  hub: "#d7e6f4",
  key: "#f7e3b0",
  arena: "#f3d2c4",
  exit: "#dde8c8",
  choke: "#e4dde8",
  optional: "#ececec",
  secret: "#e8e0f0",
  room: "#e8edf2",
};

const THING_MARK = {
  Player1Start: { label: "P1", fill: "#1f7a4c" },
  Shotgun: { label: "SG", fill: "#1f5f8b" },
  ExitSwitch: { label: "EX", fill: "#c24e1e" },
  BlueCard: { label: "B", fill: "#2b6cb0" },
  YellowCard: { label: "Y", fill: "#b7791f" },
  RedCard: { label: "R", fill: "#c53030" },
  Imp: { label: "I", fill: "#744210" },
  Zombieman: { label: "Z", fill: "#4a5568" },
  ShotgunGuy: { label: "S", fill: "#4a5568" },
};

let data = null;
let activeMap = null;
let activeStage = 0;
let openCheck = null;
let heroFrame = 0;

async function boot() {
  const res = await fetch("./data/showcase.json", { cache: "no-store" });
  if (!res.ok) {
    document.body.insertAdjacentHTML(
      "afterbegin",
      `<p class="brief-text">Missing showcase data. Run <code>python scripts/build_showcase.py</code>.</p>`
    );
    return;
  }
  data = await res.json();
  document.getElementById("course-line").textContent = data.project.course;
  document.getElementById("tagline").textContent = data.project.tagline;
  renderStages();
  renderMapList();
  selectMap(data.maps[0]?.id);
  fillBriefSelect();
  fillPlaySelect();
  renderStats();
  drawHero();
  requestAnimationFrame(tickHero);
  document.getElementById("brief-split").addEventListener("change", fillBriefSelect);
  document.getElementById("brief-load").addEventListener("click", fillPromptFromPreset);
  document.getElementById("brief-run").addEventListener("click", runBriefWalk);
  document.getElementById("prompt-generate").addEventListener("click", generateFromPrompt);
  document.getElementById("play-map").addEventListener("change", syncPlayDownload);
  document.getElementById("play-start").addEventListener("click", startPlay);
  document.getElementById("play-stop").addEventListener("click", stopPlay);
  fillPromptFromPreset();
  window.addEventListener("resize", () => {
    if (activeMap) drawMap(activeMap);
  });
}

function renderStages() {
  const rail = document.getElementById("stage-rail");
  rail.innerHTML = "";
  data.project.pipeline.forEach((stage, index) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "stage-btn";
    btn.setAttribute("role", "tab");
    btn.dataset.index = String(index);
    btn.innerHTML = `${stage.title}<small>0${index + 1}</small>`;
    btn.addEventListener("click", () => setStage(index));
    rail.appendChild(btn);
  });
  setStage(0);
}

function setStage(index) {
  activeStage = index;
  const stage = data.project.pipeline[index];
  document.querySelectorAll(".stage-btn").forEach((btn) => {
    btn.setAttribute("aria-selected", btn.dataset.index === String(index) ? "true" : "false");
  });
  const panel = document.getElementById("stage-panel");
  panel.style.animation = "none";
  // restart rise animation
  void panel.offsetWidth;
  panel.style.animation = "";
  document.getElementById("stage-title").textContent = stage.title;
  document.getElementById("stage-body").textContent = stage.body;
}

function renderMapList() {
  const list = document.getElementById("map-list");
  list.innerHTML = "";
  data.maps.forEach((map) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "map-btn";
    btn.textContent = map.id;
    btn.addEventListener("click", () => selectMap(map.id));
    list.appendChild(btn);
  });
}

function selectMap(id) {
  activeMap = data.maps.find((map) => map.id === id) || null;
  openCheck = null;
  document.querySelectorAll(".map-btn").forEach((btn) => {
    if (btn.textContent === id) btn.setAttribute("aria-current", "true");
    else btn.removeAttribute("aria-current");
  });
  if (!activeMap) return;
  drawMap(activeMap);
  renderGrader(activeMap);
  renderGraph(activeMap);
}

function layoutBounds(layout) {
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const room of layout.rooms) {
    minX = Math.min(minX, room.x);
    minY = Math.min(minY, room.y);
    maxX = Math.max(maxX, room.x + room.w);
    maxY = Math.max(maxY, room.y + room.h);
  }
  return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY };
}

function mapper(layout, canvas) {
  const pad = 36;
  const b = layoutBounds(layout);
  const scale = Math.min((canvas.width - pad * 2) / Math.max(b.w, 1), (canvas.height - pad * 2) / Math.max(b.h, 1));
  return (x, y) => ({
    x: pad + (x - b.minX) * scale,
    y: pad + (y - b.minY) * scale,
    scale,
  });
}

function drawMap(map) {
  const canvas = document.getElementById("map-canvas");
  const ctx = canvas.getContext("2d");
  const layout = map.layout;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const to = mapper(layout, canvas);
  const rooms = Object.fromEntries(layout.rooms.map((room) => [room.id, room]));

  for (const conn of layout.connections) {
    const a = rooms[conn.a];
    const b = rooms[conn.b];
    if (!a || !b) continue;
    const pa = to(a.x + a.w / 2, a.y + a.h / 2);
    const pb = to(b.x + b.w / 2, b.y + b.h / 2);
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    ctx.strokeStyle = conn.lock ? "#c24e1e" : "#1f5f8b";
    ctx.lineWidth = conn.lock ? 3 : 2;
    ctx.setLineDash(conn.kind === "lift" ? [6, 4] : []);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  for (const room of layout.rooms) {
    const p = to(room.x, room.y);
    const w = room.w * p.scale;
    const h = room.h * p.scale;
    ctx.fillStyle = ROLE_FILL[room.role] || ROLE_FILL.room;
    ctx.strokeStyle = "#1c2a38";
    ctx.lineWidth = 1.5;
    ctx.fillRect(p.x, p.y, w, h);
    ctx.strokeRect(p.x, p.y, w, h);
    ctx.fillStyle = "#1c2a38";
    ctx.font = "500 12px IBM Plex Mono, monospace";
    ctx.fillText(room.id, p.x + 8, p.y + 16);
    if (room.role) {
      ctx.fillStyle = "#405468";
      ctx.fillText(room.role, p.x + 8, p.y + 30);
    }
  }

  for (const thing of layout.things) {
    const p = to(thing.x, thing.y);
    const mark = THING_MARK[thing.type] || { label: "·", fill: "#405468" };
    ctx.beginPath();
    ctx.arc(p.x, p.y, 8, 0, Math.PI * 2);
    ctx.fillStyle = mark.fill;
    ctx.fill();
    ctx.fillStyle = "#fff";
    ctx.font = "700 9px IBM Plex Mono, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(mark.label, p.x, p.y + 0.5);
    ctx.textAlign = "start";
    ctx.textBaseline = "alphabetic";
  }

  canvas.onmousemove = (event) => {
    const rect = canvas.getBoundingClientRect();
    const sx = canvas.width / rect.width;
    const sy = canvas.height / rect.height;
    const mx = (event.clientX - rect.left) * sx;
    const my = (event.clientY - rect.top) * sy;
    const hit = hitTest(layout, to, mx, my);
    document.getElementById("map-hint").textContent = hit || "Hover a room or thing.";
  };
}

function hitTest(layout, to, mx, my) {
  for (const thing of layout.things) {
    const p = to(thing.x, thing.y);
    if ((p.x - mx) ** 2 + (p.y - my) ** 2 <= 100) {
      return `${thing.type} @ (${thing.x}, ${thing.y})`;
    }
  }
  for (const room of [...layout.rooms].reverse()) {
    const p = to(room.x, room.y);
    const w = room.w * p.scale;
    const h = room.h * p.scale;
    if (mx >= p.x && mx <= p.x + w && my >= p.y && my <= p.y + h) {
      return `${room.id}${room.role ? ` · ${room.role}` : ""} · floor ${room.floor_height ?? 0}`;
    }
  }
  return "";
}

function renderGrader(map) {
  const g = map.grader;
  document.getElementById("g-playable").textContent = g.playable ? "yes" : "no";
  document.getElementById("g-playable").className = g.playable ? "ok" : "bad";
  document.getElementById("g-traj").textContent = Number(g.trajectory).toFixed(3);
  document.getElementById("g-design").textContent = Number(g.design).toFixed(3);
  document.getElementById("g-headline").textContent = Number(g.headline).toFixed(3);
  const list = document.getElementById("g-checks");
  list.innerHTML = "";
  for (const name of g.check_order) {
    const item = g.checks[name];
    if (!item) continue;
    const wrap = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `check ${item.pass ? "pass" : "fail"}`;
    btn.setAttribute("aria-expanded", openCheck === name ? "true" : "false");
    btn.textContent = `${item.pass ? "PASS" : "FAIL"}  ${name}`;
    btn.addEventListener("click", () => {
      openCheck = openCheck === name ? null : name;
      renderGrader(map);
    });
    wrap.appendChild(btn);
    if (openCheck === name) {
      const detail = document.createElement("p");
      detail.className = "check-detail";
      detail.textContent = item.detail || item.blurb || "";
      wrap.appendChild(detail);
    }
    list.appendChild(wrap);
  }
}

function renderGraph(map) {
  document.getElementById("graph-json").textContent = JSON.stringify(map.graph, null, 2);
  const legend = document.getElementById("graph-legend");
  const rooms = map.graph.rooms || [];
  const links = map.graph.links || [];
  const things = map.graph.things || [];
  legend.innerHTML = `
    <div class="legend-item"><strong>${rooms.length} rooms</strong>Roles and sizes only. No x/y.</div>
    <div class="legend-item"><strong>${links.length} links</strong>${links.filter((l) => l.lock).length} locked · packer places facing edges.</div>
    <div class="legend-item"><strong>${things.length} things</strong>Cards, start, monsters, exit switch.</div>
    <div class="legend-item"><strong>Grader source of truth</strong>Python layered_metrics on the packed layout. Critic predicts; it does not replace the grader.</div>
  `;
}

function playableMaps() {
  const rows = (data.maps || []).filter((map) => map.wad);
  const promptOpt = document.getElementById("play-map");
  if (promptOpt && [...promptOpt.options].some((opt) => opt.value === "prompt") && !rows.some((m) => m.id === "prompt")) {
    rows.unshift({ id: "prompt", wad: "maps/prompt.wad" });
  }
  return rows;
}

function fillPlaySelect() {
  const pick = document.getElementById("play-map");
  const rows = playableMaps();
  pick.innerHTML = rows.map((map) => `<option value="${map.id}">${map.id}</option>`).join("");
  syncPlayDownload();
  const status = document.getElementById("play-status");
  if (!rows.length) {
    status.textContent = "No playable WADs yet. Run python scripts/build_showcase.py";
  }
}

function selectedPlayMap() {
  const id = document.getElementById("play-map").value;
  return playableMaps().find((map) => map.id === id) || null;
}

function syncPlayDownload() {
  const map = selectedPlayMap();
  const link = document.getElementById("play-download");
  if (!map?.wad) {
    link.removeAttribute("href");
    link.setAttribute("aria-disabled", "true");
    return;
  }
  link.href = `./${map.wad}`;
  link.download = `${map.id}.wad`;
  link.removeAttribute("aria-disabled");
}

async function playerReady() {
  try {
    const res = await fetch("./player/settings.js", { cache: "no-store" });
    if (!res.ok) return false;
    const text = await res.text();
    return text.includes("freedoom2.wad");
  } catch {
    return false;
  }
}

async function startPlay() {
  const map = selectedPlayMap();
  const status = document.getElementById("play-status");
  if (!map?.wad) {
    status.textContent = "No WAD for that level.";
    return;
  }
  status.textContent = "Checking browser engine…";
  await launchWad(map.wad, map.id);
}

function stopPlay() {
  const frame = document.getElementById("play-frame");
  const wrap = document.getElementById("play-frame-wrap");
  const stop = document.getElementById("play-stop");
  frame.src = "about:blank";
  wrap.hidden = true;
  stop.hidden = true;
  document.getElementById("play-status").textContent = "Stopped. Pick a level and Launch again when ready.";
}

function promptText() {
  return (document.getElementById("prompt-input").value || "").trim();
}

function fillBriefSelect() {
  const split = document.getElementById("brief-split").value;
  const pick = document.getElementById("brief-pick");
  const rows = data.briefs[split] || [];
  pick.innerHTML = rows.map((row) => `<option value="${row.id}">${row.id}</option>`).join("");
}

function currentPreset() {
  const split = document.getElementById("brief-split").value;
  const id = document.getElementById("brief-pick").value;
  return (data.briefs[split] || []).find((row) => row.id === id) || null;
}

function fillPromptFromPreset() {
  const brief = currentPreset();
  if (!brief) return;
  document.getElementById("prompt-input").value = brief.text;
  document.getElementById("brief-walk").innerHTML = "";
  document.getElementById("prompt-status").textContent =
    `Loaded preset ${brief.id}. Edit freely, then Walk through or Generate & play.`;
}

function runBriefWalk() {
  const text = promptText();
  if (!text) {
    document.getElementById("prompt-status").textContent = "Type a prompt first.";
    return;
  }
  const preset = currentPreset();
  const hold =
    preset && text === preset.text
      ? (data.stats.holdout?.rows || []).find((row) => row.brief_id === preset.id)
      : null;
  const sample = activeMap || data.maps[0];
  const steps = [
    `Your brief: ${escapeHtml(text)}`,
    `Student emits a room graph (rooms / links / things). Coordinates are forbidden in the prompt.`,
    `Packer expands the graph: hub lock routing, facing links only, Shotgun and ExitSwitch if missing.`,
    sample
      ? `Example packed map on this page: <strong>${sample.id}</strong> · headline ${Number(sample.grader.headline).toFixed(3)} · checks ${sample.grader.n_pass}/${sample.grader.n_checks}.`
      : `Open a map in the explorer to see a packed layout.`,
    hold
      ? `Holdout row for preset <code>${preset.id}</code>: parsed=${hold.parsed} hull=${hold.playable_ok} verified=${hold.generator_ok}${hold.headline != null ? ` headline=${hold.headline}` : ""}.`
      : `Generate locally with <code>python scripts/serve_showcase.py</code> then <strong>Generate &amp; play</strong>, or <code>python scripts/demo_level.py "…"</code>.`,
    `Stage 3 writes a PWAD only when the hull gate passes. The Play section loads it in GZDoom WASM.`,
  ];
  const list = document.getElementById("brief-walk");
  list.innerHTML = "";
  steps.forEach((html, i) => {
    const li = document.createElement("li");
    li.innerHTML = html;
    li.style.opacity = "0";
    li.style.transform = "translateY(6px)";
    list.appendChild(li);
    requestAnimationFrame(() => {
      setTimeout(() => {
        li.style.transition = "opacity 220ms ease, transform 220ms ease";
        li.style.opacity = "1";
        li.style.transform = "translateY(0)";
      }, i * 90);
    });
  });
  document.getElementById("prompt-status").textContent = "Walkthrough ready for your typed brief.";
}

function escapeHtml(text) {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function launchWad(relPath, label) {
  return playerReady().then((ok) => {
    const status = document.getElementById("play-status");
    const wrap = document.getElementById("play-frame-wrap");
    const frame = document.getElementById("play-frame");
    const stop = document.getElementById("play-stop");
    if (!ok) {
      status.innerHTML =
        'Browser engine missing. Run <code>python scripts/fetch_web_player.py</code> then reload. WAD is still at <code>' +
        escapeHtml(relPath) +
        "</code>.";
      return false;
    }
    const file = `../${relPath}`;
    frame.src = `./player/index.html?file=${encodeURIComponent(file)}&args=${encodeURIComponent("+map MAP01")}`;
    wrap.hidden = false;
    stop.hidden = false;
    status.textContent = `Launching ${label} on Freedoom Phase 2. Click the game view for mouse look.`;
    wrap.scrollIntoView({ behavior: "smooth", block: "nearest" });
    return true;
  });
}

async function generateFromPrompt() {
  const text = promptText();
  const status = document.getElementById("prompt-status");
  if (!text) {
    status.textContent = "Type a prompt first.";
    return;
  }
  status.textContent = "Generate → concept art and a playable map…";
  document.getElementById("prompt-generate").disabled = true;
  try {
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: text, attempts: 8 }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok || !body.ok) {
      const err = body.error || res.statusText || "generate failed";
      status.innerHTML = `Generate failed (${escapeHtml(String(err))}). Use <code>python scripts/serve_showcase.py</code> so <code>/api/generate</code> is available.`;
      return;
    }
    if (!body.grader?.playable) {
      status.textContent = "Grader refused the map after rebuild attempts.";
      return;
    }
    const pick = document.getElementById("play-map");
    if (![...pick.options].some((opt) => opt.value === "prompt")) {
      const opt = document.createElement("option");
      opt.value = "prompt";
      opt.textContent = "prompt (your brief)";
      pick.prepend(opt);
    }
    pick.value = "prompt";
    const grader = {
      playable: body.grader.playable,
      trajectory: body.grader.trajectory,
      design: body.grader.design,
      headline: body.grader.headline,
      n_pass: body.grader.n_pass,
      n_checks: body.grader.n_checks,
      checks: Object.fromEntries(
        (body.grader.check_order || Object.keys(body.grader.checks || {})).map((name) => [
          name,
          { pass: Boolean(body.grader.checks?.[name]), detail: "", blurb: "" },
        ])
      ),
      check_order: body.grader.check_order || Object.keys(body.grader.checks || {}),
    };
    const existing = data.maps.find((map) => map.id === "prompt");
    if (existing) {
      existing.wad = body.wad;
      existing.graph = body.graph;
      existing.grader = grader;
    } else {
      data.maps.unshift({ id: "prompt", wad: body.wad, graph: body.graph, grader });
    }
    syncPlayDownload();
    const attemptBit =
      body.source === "student" && body.attempt
        ? ` · attempt ${body.attempt}/${body.attempts || 8}`
        : body.source === "backup"
          ? " · backup after failed samples"
          : "";
    const repairBit = body.repairs?.length ? ` · repaired ${body.repairs.join(",")}` : "";
    const art = document.getElementById("prompt-art");
    if (body.concept) {
      art.hidden = false;
      art.alt = body.concept_stub ? "Concept stub (WebUI unavailable)" : "Concept art for this brief";
      art.src = `./${body.concept}?t=${Date.now()}`;
    }
    const artBit = body.concept_stub ? " · concept stub" : body.concept ? " · concept art" : "";
    status.textContent = `Playable · source=${body.source}${attemptBit}${repairBit} · headline=${Number(body.grader.headline).toFixed(3)} · checks ${body.grader.n_pass}/${body.grader.n_checks}${artBit}`;
    await launchWad(body.wad, "prompt");
  } catch (err) {
    status.innerHTML =
      'Cannot reach <code>/api/generate</code>. Start <code>python scripts/serve_showcase.py</code> instead of plain <code>http.server</code>.';
  } finally {
    document.getElementById("prompt-generate").disabled = false;
  }
}

function renderStats() {
  const hold = data.stats.holdout;
  const grid = document.getElementById("stat-grid");
  const verified = hold ? `${hold.verified_finishable}/${hold.n}` : "—";
  const playable = hold ? `${hold.playable}/${hold.n}` : "—";
  grid.innerHTML = `
    <div class="stat"><div class="label">Layouts</div><div class="value">${data.stats.layouts}</div></div>
    <div class="stat"><div class="label">Train briefs</div><div class="value">${data.stats.train_briefs}</div></div>
    <div class="stat"><div class="label">Hull-playable</div><div class="value">${playable}</div></div>
    <div class="stat quote"><div class="label">Verified-finishable</div><div class="value">${verified}</div></div>
  `;
  const tbody = document.querySelector("#holdout-table tbody");
  tbody.innerHTML = "";
  if (!hold?.rows?.length) {
    tbody.innerHTML = `<tr><td colspan="4">No holdout_report.json yet. Run generate_level.py --holdout after a fit.</td></tr>`;
    return;
  }
  for (const row of hold.rows) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${row.brief_id}</td>
      <td class="${row.parsed ? "ok" : "bad"}">${row.parsed ? "yes" : "no"}</td>
      <td class="${row.playable_ok ? "ok" : "bad"}">${row.playable_ok ? "yes" : "no"}</td>
      <td class="${row.generator_ok ? "ok" : "bad"}">${row.generator_ok ? "yes" : "no"}</td>
    `;
    tbody.appendChild(tr);
  }
}

function drawHero() {
  const canvas = document.getElementById("hero-canvas");
  if (!canvas || !data?.maps?.length) return;
  const map = data.maps.find((m) => m.id === "brine_pump_station") || data.maps[0];
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const layout = map.layout;
  const to = mapper(layout, canvas);
  const pulse = 0.5 + 0.5 * Math.sin(heroFrame / 40);

  for (const conn of layout.connections) {
    const a = layout.rooms.find((r) => r.id === conn.a);
    const b = layout.rooms.find((r) => r.id === conn.b);
    if (!a || !b) continue;
    const pa = to(a.x + a.w / 2, a.y + a.h / 2);
    const pb = to(b.x + b.w / 2, b.y + b.h / 2);
    ctx.beginPath();
    ctx.moveTo(pa.x, pa.y);
    ctx.lineTo(pb.x, pb.y);
    ctx.strokeStyle = `rgba(31, 95, 139, ${0.25 + pulse * 0.25})`;
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  for (const room of layout.rooms) {
    const p = to(room.x, room.y);
    ctx.strokeStyle = "rgba(28, 42, 56, 0.35)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(p.x, p.y, room.w * p.scale, room.h * p.scale);
  }

  const start = layout.things.find((t) => t.type === "Player1Start");
  const exit = layout.things.find((t) => t.type === "ExitSwitch");
  if (start && exit) {
    const a = to(start.x, start.y);
    const b = to(exit.x, exit.y);
    const t = (heroFrame % 120) / 120;
    const x = a.x + (b.x - a.x) * t;
    const y = a.y + (b.y - a.y) * t;
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fillStyle = "#c24e1e";
    ctx.fill();
  }
}

function tickHero() {
  heroFrame += 1;
  if (heroFrame % 2 === 0) drawHero();
  requestAnimationFrame(tickHero);
}

boot();
