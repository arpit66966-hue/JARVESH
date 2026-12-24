<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>JARVESH AI — Parkour Rush</title>
  <style>
    :root {
      --bg: #070c16;
      --card: #0e172a;
      --border: rgba(56, 189, 248, 0.28);
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --text: #e2e8f0;
      --muted: #94a3b8;
    }
    * { box-sizing: border-box; user-select: none; -webkit-user-select: none; }
    body {
      margin: 0;
      background: radial-gradient(circle at top, #122340 0%, var(--bg) 68%);
      color: var(--text);
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
    }
    header {
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
      padding: 12px 16px; background: rgba(14, 23, 42, 0.92); border-bottom: 1px solid var(--border);
    }
    .hud { display: flex; flex-wrap: wrap; gap: 8px; }
    .pill {
      background: #081020; border: 1px solid rgba(148,163,184,0.25);
      border-radius: 8px; padding: 6px 10px; font-size: 13px;
    }
    .pill strong { color: var(--accent); font-variant-numeric: tabular-nums; }
    .lobby {
      display: flex; flex-wrap: wrap; gap: 10px; align-items: end;
      padding: 12px 16px; background: rgba(8, 16, 32, 0.85); border-bottom: 1px solid rgba(148,163,184,0.14);
    }
    label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
    input, select, button {
      background: #0a1426; color: var(--text); border: 1px solid var(--border);
      border-radius: 8px; padding: 7px 10px; font-size: 13px;
    }
    button { cursor: pointer; font-weight: 600; }
    .primary { background: linear-gradient(135deg, #0284c7, #2563eb); border: none; }
    .green { background: linear-gradient(135deg, #16a34a, #0d9488); border: none; }
    .layout {
      display: grid; grid-template-columns: 1fr 270px; gap: 14px; padding: 14px 16px; flex: 1;
    }
    @media (max-width: 920px) { .layout { grid-template-columns: 1fr; } }
    .stage {
      position: relative; border-radius: 14px; overflow: hidden;
      border: 1px solid var(--border); background: #050a14;
    }
    canvas { display: block; width: 100%; height: 500px; touch-action: none; }
    @media (max-width: 640px) { canvas { height: 370px; } }
    .notice {
      position: absolute; top: 12px; left: 50%; transform: translateX(-50%);
      background: rgba(8, 16, 32, 0.92); border: 1px solid var(--amber); color: #fde68a;
      padding: 6px 14px; border-radius: 999px; font-size: 12px; display: none; white-space: nowrap;
    }
    .notice.show { display: block; }
    aside {
      background: var(--card); border: 1px solid var(--border); border-radius: 14px;
      padding: 12px; display: flex; flex-direction: column; gap: 10px;
    }
    .player-item {
      background: #081020; border: 1px solid rgba(148,163,184,0.2);
      border-radius: 8px; padding: 8px; font-size: 12px; margin-bottom: 6px;
    }
    .player-item.me { border-color: var(--accent); }
    .touch-bar {
      display: none; justify-content: space-between; gap: 12px; padding: 10px 16px 16px;
    }
    @media (hover: none) and (pointer: coarse), (max-width: 820px) { .touch-bar { display: flex; } }
    .touch-btn {
      width: 66px; height: 62px; border-radius: 14px; font-size: 20px;
      display: grid; place-items: center; touch-action: none;
    }
    .touch-btn.jump { width: 104px; background: linear-gradient(135deg, #0284c7, #22c55e); border: none; }
  </style>
</head>
<body>
  <header>
    <div><strong>JARVESH PARKOUR RUSH</strong> <span class="pill" style="margin-left:8px;">ENDLESS • NO FINISH LINE</span></div>
    <div class="hud">
      <div class="pill">Room: <strong id="hudRoom">-</strong></div>
      <div class="pill">Timer: <strong id="hudTimer">05:00</strong></div>
      <div class="pill">Score: <strong id="hudScore">0</strong></div>
      <div class="pill">Checkpoint: <strong id="hudCp">0</strong></div>
      <div class="pill">Deaths: <strong id="hudDeaths">0</strong></div>
    </div>
  </header>

  <section class="lobby">
    <label>Name <input id="nameInput" value="Player1" maxlength="20" style="width:120px" /></label>
    <label>Mode
      <select id="modeSelect">
        <option value="solo">Solo</option>
        <option value="multi" selected>Multiplayer</option>
      </select>
    </label>
    <label>Map
      <select id="mapSelect">
        <option value="city">City</option>
        <option value="desert">Desert</option>
        <option value="space">Space</option>
      </select>
    </label>
    <label>Duration Preset
      <select id="durationPreset">
        <option value="60">1 Min</option>
        <option value="300" selected>5 Min</option>
        <option value="900">15 Min</option>
        <option value="3600">1 Hour</option>
        <option value="18000">5 Hours</option>
        <option value="36000">10 Hours</option>
        <option value="custom">Custom (sec)</option>
      </select>
    </label>
    <label>Seconds (60-36000) <input id="durationInput" type="number" min="60" max="36000" value="300" style="width:105px" /></label>
    <button class="primary" id="createBtn" type="button">Create Room</button>
    <label>Code <input id="codeInput" maxlength="6" placeholder="ABC123" style="width:95px;text-transform:uppercase" /></label>
    <button class="green" id="joinBtn" type="button">Join</button>
    <button id="startBtn" type="button">Start Run</button>
    <button id="restartBtn" type="button">Reset Lobby</button>
  </section>

  <div class="layout">
    <div class="stage">
      <canvas id="canvas" width="1100" height="500"></canvas>
      <div class="notice" id="noticeBox"></div>
    </div>
    <aside>
      <strong>Players (Isolated Scores)</strong>
      <div id="playersList"></div>
      <div style="font-size:12px;color:var(--muted);line-height:1.5">
        PC: <strong>A/D</strong> or <strong>←/→</strong> move, <strong>Space/W/↑</strong> jump, <strong>R</strong> respawn.<br/>
        Checkpoints every <strong>100 pts</strong>. Death restores last checkpoint score & keeps timer running.
      </div>
    </aside>
  </div>

  <div class="touch-bar">
    <div style="display:flex;gap:10px;">
      <button class="touch-btn" id="leftBtn" type="button">◀</button>
      <button class="touch-btn" id="rightBtn" type="button">▶</button>
    </div>
    <button class="touch-btn jump" id="jumpBtn" type="button">JUMP</button>
  </div>

  <script>
    (() => {
      const CHECKPOINT_STEP = 100;
      const canvas = document.getElementById("canvas");
      const ctx = canvas.getContext("2d");

      const ui = {
        room: document.getElementById("hudRoom"),
        timer: document.getElementById("hudTimer"),
        score: document.getElementById("hudScore"),
        cp: document.getElementById("hudCp"),
        deaths: document.getElementById("hudDeaths"),
        name: document.getElementById("nameInput"),
        mode: document.getElementById("modeSelect"),
        map: document.getElementById("mapSelect"),
        preset: document.getElementById("durationPreset"),
        duration: document.getElementById("durationInput"),
        code: document.getElementById("codeInput"),
        createBtn: document.getElementById("createBtn"),
        joinBtn: document.getElementById("joinBtn"),
        startBtn: document.getElementById("startBtn"),
        restartBtn: document.getElementById("restartBtn"),
        players: document.getElementById("playersList"),
        notice: document.getElementById("noticeBox"),
      };

      let ws = null;
      let roomCode = null;
      let myId = null;
      let status = "waiting";
      let remainingSec = 300;
      let serverPlayers = [];
      let lastSync = 0;

      const input = { left: false, right: false, jump: false };
      const player = {
        x: 50, y: 310, w: 30, h: 38, vx: 0, vy: 0,
        onGround: false, maxX: 50, score: 0, cp: 0, deaths: 0,
      };

      let platforms = [];
      let checkpointsX = [];

      function showNotice(msg) {
        ui.notice.textContent = msg;
        ui.notice.classList.add("show");
        clearTimeout(showNotice._t);
        showNotice._t = setTimeout(() => ui.notice.classList.remove("show"), 2000);
      }

      function fmtTime(s) {
        const sec = Math.max(0, Math.floor(s));
        const h = Math.floor(sec / 3600);
        const m = Math.floor((sec % 3600) / 60);
        const r = sec % 60;
        return h > 0
          ? `${String(h).padStart(2,"0")}:${String(m).padStart(2,"0")}:${String(r).padStart(2,"0")}`
          : `${String(m).padStart(2,"0")}:${String(r).padStart(2,"0")}`;
      }

      function resetMap() {
        platforms = [{ x: 0, y: 380, w: 340, h: 26, start: true }];
        checkpointsX = [];
        extendMap(3200);
      }

      function extendMap(targetX) {
        let last = platforms[platforms.length - 1];
        let i = platforms.length;
        while (last.x + last.w < targetX) {
          const gap = 75 + ((i * 37) % 85);
          const w = 140 + ((i * 53) % 140);
          const dy = ((i * 29) % 110) - 55;
          const y = Math.max(200, Math.min(420, last.y + dy));
          last = { x: last.x + last.w + gap, y, w, h: 24, start: false };
          platforms.push(last);
          i++;
        }
      }

      function sendWs(payload) {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify(payload));
        }
      }

      function connectWs(code) {
        if (ws) ws.close();
        const proto = location.protocol === "https:" ? "wss:" : "ws:";
        const name = encodeURIComponent(ui.name.value.trim() || "Player");
        ws = new WebSocket(`${proto}//${location.host}/ws/parkour/${code}?name=${name}`);

        ws.onmessage = (ev) => {
          const msg = JSON.parse(ev.data);
          if (msg.type === "joined") {
            myId = msg.player_id;
            roomCode = msg.code;
            ui.room.textContent = roomCode;
          } else if (msg.type === "notice") {
            showNotice(msg.message);
          } else if (msg.type === "error") {
            showNotice(msg.message);
          } else if (msg.type === "respawned") {
            player.x = 50; player.y = 310; player.vx = 0; player.vy = 0;
            player.score = msg.score; player.cp = msg.checkpoint;
            player.maxX = 50 + player.score * 12;
            showNotice(`Respawned • Score restored: ${msg.score}`);
          } else if (msg.type === "state") {
            status = msg.status;
            remainingSec = msg.remaining_seconds;
            serverPlayers = msg.players || [];
            const me = serverPlayers.find(p => p.id === myId);
            if (me) {
              player.deaths = me.deaths;
              player.cp = me.checkpoint;
              if (me.distance === 0 && player.x > 160) {
                player.x = 50; player.y = 310; player.vx = 0; player.vy = 0;
                player.score = me.score;
              }
            }
            renderPlayers();
          }
        };
      }

      function renderPlayers() {
        const sorted = [...serverPlayers].sort((a, b) => b.score - a.score || b.distance - a.distance);
        ui.players.innerHTML = sorted.map((p, idx) => `
          <div class="player-item ${p.id === myId ? "me" : ""}">
            <strong>#${idx + 1} ${p.name}</strong> — ${p.score} pts<br/>
            <span style="color:var(--muted)">CP ${p.checkpoint * 100} • ${Math.floor(p.distance)}m • Deaths ${p.deaths}</span>
          </div>
        `).join("");
      }

      function respawnSelf(reason) {
        const cpScore = player.cp * CHECKPOINT_STEP;
        player.deaths += 1;
        player.score = cpScore;
        player.x = 50; player.y = 310; player.vx = 0; player.vy = 0; player.onGround = false;
        showNotice(`${reason} • Restored ${cpScore} pts`);
        sendWs({ type: "death" });
      }

      ui.preset.addEventListener("change", () => {
        if (ui.preset.value !== "custom") ui.duration.value = ui.preset.value;
      });

      ui.createBtn.addEventListener("click", async () => {
        const dur = Math.max(60, Math.min(36000, Number(ui.duration.value) || 300));
        const res = await fetch("/api/parkour/create", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mode: ui.mode.value,
            difficulty: "normal",
            map_id: ui.map.value,
            duration: dur,
          }),
        });
        const data = await res.json();
        if (!res.ok) return showNotice(data.detail || "Create failed");
        ui.code.value = data.code;
        resetMap();
        player.score = 0; player.cp = 0; player.deaths = 0; player.maxX = 50;
        connectWs(data.code);
      });

      ui.joinBtn.addEventListener("click", () => {
        const c = ui.code.value.trim().toUpperCase();
        if (!c) return showNotice("Enter room code");
        resetMap();
        connectWs(c);
      });

      ui.startBtn.addEventListener("click", () => sendWs({ type: "start" }));
      ui.restartBtn.addEventListener("click", () => {
        player.score = 0; player.cp = 0; player.deaths = 0; player.x = 50; player.y = 310; player.maxX = 50;
        resetMap();
        sendWs({ type: "restart" });
      });

      window.addEventListener("keydown", (e) => {
        if (["ArrowLeft", "KeyA"].includes(e.code)) input.left = true;
        if (["ArrowRight", "KeyD"].includes(e.code)) input.right = true;
        if (["Space", "ArrowUp", "KeyW"].includes(e.code)) { e.preventDefault(); input.jump = true; }
        if (e.code === "KeyR") respawnSelf("Manual Respawn");
      });
      window.addEventListener("keyup", (e) => {
        if (["ArrowLeft", "KeyA"].includes(e.code)) input.left = false;
        if (["ArrowRight", "KeyD"].includes(e.code)) input.right = false;
      });

      const bindHold = (el, key) => {
        const on = (e) => { e.preventDefault(); input[key] = true; };
        const off = (e) => { e.preventDefault(); input[key] = false; };
        el.addEventListener("pointerdown", on);
        el.addEventListener("pointerup", off);
        el.addEventListener("pointercancel", off);
        el.addEventListener("pointerleave", off);
      };
      bindHold(document.getElementById("leftBtn"), "left");
      bindHold(document.getElementById("rightBtn"), "right");
      document.getElementById("jumpBtn").addEventListener("pointerdown", (e) => { e.preventDefault(); input.jump = true; });

      let prevMs = performance.now();
      function frame(nowMs) {
        const dt = Math.min(0.05, (nowMs - prevMs) / 1000);
        prevMs = nowMs;

        if (status === "running") {
          remainingSec = Math.max(0, remainingSec - dt);
          if (input.left && !input.right) player.vx = -320;
          else if (input.right && !input.left) player.vx = 320;
          else player.vx *= 0.78;

          if (input.jump && player.onGround) { player.vy = -530; player.onGround = false; }
          input.jump = false;

          player.vy += 1160 * dt;
          const prevBottom = player.y + player.h;
          player.x = Math.max(0, player.x + player.vx * dt);
          player.y += player.vy * dt;
          player.onGround = false;

          extendMap(player.x + 1800);
          for (const p of platforms) {
            if (player.x + player.w > p.x && player.x < p.x + p.w && prevBottom <= p.y + 10 && player.y + player.h >= p.y && player.vy >= 0) {
              player.y = p.y - player.h;
              player.vy = 0;
              player.onGround = true;
            }
          }

          if (player.x > player.maxX) {
            const gain = Math.floor((player.x - player.maxX) / 12);
            if (gain > 0) {
              player.score += gain;
              player.maxX = player.x;
              const newCp = Math.floor(player.score / CHECKPOINT_STEP);
              if (newCp > player.cp) {
                player.cp = newCp;
                checkpointsX.push(player.x);
                showNotice(`Checkpoint ${newCp * 100} Reached!`);
              }
            }
          }

          if (player.y > canvas.height + 90) respawnSelf("Fallen");

          if (nowMs - lastSync > 220) {
            lastSync = nowMs;
            sendWs({ type: "progress", distance: (player.x - 50) / 10, score: player.score });
          }
        }

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        const camX = Math.max(0, player.x - canvas.width * 0.28);

        for (const p of platforms) {
          const sx = p.x - camX;
          if (sx + p.w < -40 || sx > canvas.width + 40) continue;
          ctx.fillStyle = p.start ? "#0284c7" : "#1e293b";
          ctx.fillRect(sx, p.y, p.w, p.h);
          ctx.strokeStyle = "#38bdf8";
          ctx.strokeRect(sx, p.y, p.w, p.h);
        }

        for (const cx of checkpointsX) {
          const sx = cx - camX;
          ctx.strokeStyle = "#22c55e";
          ctx.setLineDash([6, 6]);
          ctx.beginPath(); ctx.moveTo(sx, 40); ctx.lineTo(sx, canvas.height - 10); ctx.stroke();
          ctx.setLineDash([]);
        }

        for (const sp of serverPlayers) {
          if (sp.id === myId) continue;
          const rx = 50 + (sp.distance || 0) * 10 - camX;
          ctx.fillStyle = "rgba(245,158,11,0.7)";
          ctx.fillRect(rx, 310, 30, 38);
          ctx.fillStyle = "#fde68a"; ctx.font = "11px sans-serif";
          ctx.fillText(sp.name || "Peer", rx, 302);
        }

        const px = player.x - camX;
        ctx.fillStyle = "#38bdf8";
        ctx.fillRect(px, player.y, player.w, player.h);
        ctx.fillStyle = "#f8fafc"; ctx.font = "bold 12px sans-serif";
        ctx.fillText(ui.name.value || "You", px, player.y - 8);

        ui.timer.textContent = fmtTime(remainingSec);
        ui.score.textContent = String(player.score);
        ui.cp.textContent = String(player.cp * CHECKPOINT_STEP);
        ui.deaths.textContent = String(player.deaths);

        requestAnimationFrame(frame);
      }

      resetMap();
      requestAnimationFrame(frame);
    })();
  </script>
</body>
</html>
