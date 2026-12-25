(function () {
  const $ = (id) => document.getElementById(id);
  const GLYPH = { P: "♙", N: "♘", B: "♗", R: "♖", Q: "♕", K: "♔", p: "♟", n: "♞", b: "♝", r: "♜", q: "♛", k: "♚" };
  const RPS = { rock: "✊ Rock", paper: "✋ Paper", scissors: "✌️ Scissors" };
  const FILES = "abcdefgh";
  const LETTERS = "abcdefghijklmnopqrstuvwxyz".split("");

  let games = [];
  let ws = null, code = null, mySlot = null, myGame = null, myMode = null;
  let state = null, players = [], selected = null, toastTimer = null;

  function send(type, data) {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type, data }));
  }

  function mk(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }

  function canPlay() {
    return myMode === "solo" || players.length === 2;
  }

  function nameOf(id) {
    const g = games.find((x) => x.id === id);
    return g ? g.name : id;
  }

  // ---------- Menu ----------
  async function loadGames() {
    games = await (await fetch("/api/games")).json();
    const grid = $("gameGrid");
    grid.innerHTML = "";
    games.forEach((g) => {
      if (g.id === "pvp" || g.url === "/pvp") return;
      const card = mk("div", "gcard");
      card.appendChild(mk("div", "gemoji", g.emoji));
      card.appendChild(mk("div", "gname", g.name));
      const row = mk("div", "row");
      const solo = mk("button", "", "Solo");
      const multi = mk("button", "ghost", "Multiplayer");
      solo.onclick = () => createRoom(g.id, "solo");
      multi.onclick = () => createRoom(g.id, "multi");
      row.append(solo, multi);
      card.appendChild(row);
      grid.appendChild(card);
    });
    addParkourCard(grid);
    addPvpCard(grid);
  }

  // PARKOUR RUSH card: ye apne alag page (/parkour) par le jaata hai
  function addParkourCard(grid) {
    const card = mk("div", "gcard");
    card.appendChild(mk("div", "gemoji", "🏃"));
    card.appendChild(mk("div", "gname", "Parkour Rush"));
    const row = mk("div", "row");
    const open = mk("button", "", "Play (Solo / Room)");
    open.onclick = () => { window.location.href = "/parkour"; };
    row.append(open);
    card.appendChild(row);
    grid.appendChild(card);
  }

  // JARVESH PvP card: ye apne alag 3D arena (/pvp) par le jaata hai
  function addPvpCard(grid) {
    const card = mk("div", "gcard");
    card.appendChild(mk("div", "gemoji", "⚔️"));
    card.appendChild(mk("div", "gname", "JARVESH PvP"));
    const row = mk("div", "row");
    const open = mk("button", "", "Play (Bot / MP)");
    open.onclick = () => { window.location.href = "/pvp"; };
    row.append(open);
    card.appendChild(row);
    grid.appendChild(card);
  }

  async function createRoom(game, mode) {
    $("menuError").textContent = "";
    const res = await fetch("/api/game/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ game, mode }),
    });
    const data = await res.json();
    if (!res.ok) {
      $("menuError").textContent = data.detail || "Room nahi ban paya.";
      return;
    }
    connect(data.code, mode);
  }

  function joinByCode() {
    const c = $("codeInput").value.trim().toUpperCase();
    if (c.length !== 5) {
      $("menuError").textContent = "5 character ka Room Code daalein.";
      return;
    }
    $("menuError").textContent = "";
    connect(c, null);
  }

  // ---------- Screens & connection ----------
  function showMenu(err) {
    if (ws) { ws.onclose = null; ws.close(); }
    ws = null; code = null; state = null; players = []; mySlot = null; selected = null;
    $("room").classList.add("hidden");
    $("menu").classList.remove("hidden");
    $("menuError").textContent = err || "";
    history.replaceState(null, "", "/games");
  }

  function connect(roomCode, mode) {
    if (ws) { ws.onclose = null; ws.close(); }
    code = roomCode;
    myMode = mode;
    state = null; players = []; mySlot = null; selected = null;
    $("menu").classList.add("hidden");
    $("room").classList.remove("hidden");
    $("roomCode").textContent = code;
    $("status").textContent = "Connect ho raha hai...";
    history.replaceState(null, "", "/games?room=" + code);

    const proto = location.protocol === "https:" ? "wss://" : "ws://";
    ws = new WebSocket(proto + location.host + "/ws/game/" + code);
    ws.onmessage = (e) => handle(JSON.parse(e.data));
    ws.onclose = () => { if (code) $("status").textContent = "Connection toot gaya. Page refresh karein."; };
  }

  function handle(msg) {
    if (msg.type === "error") {
      showMenu(msg.message);
      return;
    }
    if (msg.type === "notice") {
      toast(msg.message);
      return;
    }
    if (msg.type === "joined") {
      mySlot = msg.slot;
      myGame = msg.game;
      myMode = msg.mode;
      $("roomTitle").textContent = nameOf(myGame);
      $("mySlot").textContent = mySlot;
      $("inviteWrap").classList.toggle("hidden", myMode === "solo");
      $("inviteBox").textContent = location.origin + "/games?room=" + code;
      return;
    }
    if (msg.type === "state") {
      state = msg.view;
      players = msg.players;
      selected = null;
      render();
    }
  }

  function toast(text) {
    $("toast").textContent = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => ($("toast").textContent = ""), 2500);
  }

  // ---------- Rendering ----------
  function outcome() {
    const s = state;
    if (!s.over) return "";
    if (s.winner === "draw") return "draw";
    if (myGame === "hangman" || myGame === "numguess") {
      return (s.winner === "guesser") === (mySlot === s.guesser) ? "win" : "lose";
    }
    return s.winner === mySlot ? "win" : "lose";
  }

  function statusText() {
    if (myMode === "multi" && players.length < 2) return "Doosre player ka intezaar... Invite link bhejein.";
    const out = outcome();
    if (out === "win") return "🎉 Aap jeet gaye!";
    if (out === "lose") return "😔 Aap haar gaye.";
    if (out === "draw") return "🤝 Draw!";
    if (myGame === "rps") return state.picks[mySlot] ? "Opponent ka intezaar..." : "Apni choice chunein";
    if (myGame === "hangman" || myGame === "numguess") {
      if (state.phase === "set") return mySlot === "X" ? "Word / number set karein" : "Setter ka intezaar...";
      return state.guesser === mySlot ? "Aapka turn: guess karein" : "Opponent guess kar raha hai";
    }
    return state.turn === mySlot ? "Aapka turn" : "Opponent ka turn";
  }

  function render() {
    renderBoard();
    $("againBtn").classList.toggle("hidden", !state.over);
    $("status").textContent = statusText();
  }

  function renderBoard() {
    const board = $("board"), extra = $("extra");
    board.innerHTML = "";
    extra.innerHTML = "";
    board.className = "board " + myGame;
    if (myGame === "tictactoe") renderTTT(board);
    else if (myGame === "connect4") renderC4(board);
    else if (myGame === "chess") renderChess(board);
    else if (myGame === "rps") renderRPS(extra);
    else if (myGame === "hangman") renderHangman(extra);
    else if (myGame === "numguess") renderNum(extra);
  }

  function renderTTT(board) {
    state.board.forEach((v, i) => {
      const c = mk("button", "cell " + v + (state.line.includes(i) ? " win" : ""), v);
      c.disabled = !canPlay() || state.over || state.turn !== mySlot || !!v;
      c.onclick = () => send("move", { index: i });
      board.appendChild(c);
    });
  }

  function renderC4(board) {
    state.board.forEach((row, r) => row.forEach((v, c) => {
      const isWin = state.line.some((p) => p[0] === r && p[1] === c);
      const d = mk("button", "cell c4 " + v + (isWin ? " win" : ""), v ? "●" : "");
      d.disabled = !canPlay() || state.over || state.turn !== mySlot;
      d.onclick = () => send("move", { col: c });
      board.appendChild(d);
    }));
  }

  function fenRow(row) {
    const out = [];
    for (const ch of row) {
      if (/\d/.test(ch)) for (let k = 0; k < Number(ch); k++) out.push("");
      else out.push(ch);
    }
    return out;
  }

  function renderChess(board) {
    const rows = state.fen.split(" ")[0].split("/").map(fenRow);
    const flip = mySlot === "O";
    const last = state.last || "";
    for (let vi = 0; vi < 8; vi++) {
      for (let hi = 0; hi < 8; hi++) {
        const r = flip ? 7 - vi : vi;
        const f = flip ? 7 - hi : hi;
        const sq = FILES[f] + (8 - r);
        const piece = rows[r][f];
        const cls = ["sq", (r + f) % 2 === 1 ? "dark" : "light"];
        if (last.includes(sq)) cls.push("last");
        if (sq === selected) cls.push("sel");
        if (piece) cls.push(piece === piece.toUpperCase() ? "white" : "black");
        const d = mk("button", cls.join(" "), GLYPH[piece] || "");
        d.onclick = () => chessClick(sq, piece);
        board.appendChild(d);
      }
    }
  }

  function chessClick(sq, piece) {
    if (!canPlay() || state.over || state.turn !== mySlot) return;
    const mine = !!piece && ((piece === piece.toUpperCase()) === (mySlot === "X"));
    if (mine) {
      selected = selected === sq ? null : sq;
      render();
      return;
    }
    if (selected) {
      send("move", { uci: selected + sq });
      selected = null;
      render();
    }
  }

  function showPick(p) {
    if (!p) return "—";
    if (p === "hidden") return "🙈 chhupa hai";
    return RPS[p];
  }

  function renderRPS(extra) {
    const mine = state.picks[mySlot];
    const other = mySlot === "X" ? "O" : "X";
    const wrap = mk("div", "rps");
    Object.keys(RPS).forEach((k) => {
      const b = mk("button", "rpsbtn" + (mine === k ? " picked" : ""), RPS[k]);
      b.disabled = !canPlay() || state.over || !!mine;
      b.onclick = () => send("move", { choice: k });
      wrap.appendChild(b);
    });
    extra.appendChild(wrap);
    extra.appendChild(mk("p", "info", "Aap: " + showPick(mine) + "   |   Opponent: " + showPick(state.picks[other])));
  }

  function inputRow(placeholder, type, label, onSubmit) {
    const row = mk("div", "row");
    const inp = mk("input", "inp");
    inp.type = type;
    inp.placeholder = placeholder;
    const btn = mk("button", "", label);
    const go = () => {
      const v = inp.value.trim();
      if (v) onSubmit(v);
    };
    btn.onclick = go;
    inp.onkeydown = (e) => { if (e.key === "Enter") go(); };
    row.append(inp, btn);
    return row;
  }

  function renderHangman(extra) {
    if (state.phase === "set") {
      if (mySlot === "X") {
        extra.appendChild(inputRow("Word (A-Z, min 3)", "text", "Set Word", (v) => send("move", { word: v })));
      } else {
        extra.appendChild(mk("p", "info", "Setter word set kar raha hai..."));
      }
      return;
    }
    const mask = state.over ? state.word : state.masked;
    extra.appendChild(mk("div", "mask", mask || ""));
    extra.appendChild(mk("p", "info", "Galat guesses: " + state.misses + " / 6"));
    const grid = mk("div", "letters");
    LETTERS.forEach((ch) => {
      const b = mk("button", "", ch.toUpperCase());
      b.disabled = !canPlay() || state.over || state.guesser !== mySlot || state.guessed.includes(ch);
      b.onclick = () => send("move", { letter: ch });
      grid.appendChild(b);
    });
    extra.appendChild(grid);
  }

  function renderNum(extra) {
    if (state.phase === "set") {
      if (mySlot === "X") {
        extra.appendChild(inputRow("Secret (1-100)", "number", "Set Number", (v) => send("move", { number: parseInt(v, 10) })));
      } else {
        extra.appendChild(mk("p", "info", "Setter number set kar raha hai..."));
      }
    } else if (state.guesser === mySlot && !state.over) {
      extra.appendChild(inputRow("Guess (1-100)", "number", "Guess", (v) => send("move", { number: parseInt(v, 10) })));
    }
    if (state.over && state.secret != null) {
      extra.appendChild(mk("p", "info", "Secret number tha: " + state.secret));
    }
    const list = mk("ul", "hist");
    state.history.forEach((h) => list.appendChild(mk("li", "", h.n + " → " + h.hint)));
    extra.appendChild(list);
  }

  // ---------- Buttons ----------
  $("joinBtn").addEventListener("click", joinByCode);
  $("codeInput").addEventListener("keydown", (e) => { if (e.key === "Enter") joinByCode(); });
  $("againBtn").addEventListener("click", () => send("reset"));
  $("leaveBtn").addEventListener("click", () => showMenu(""));
  $("copyBtn").addEventListener("click", () => {
    const text = $("inviteBox").textContent;
    const done = () => {
      $("copyBtn").textContent = "Copy ho gaya ✓";
      setTimeout(() => ($("copyBtn").textContent = "Invite Link Copy karein"), 1500);
    };
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand("copy"); done(); } catch (e) {}
      ta.remove();
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
  });

  // ---------- Start ----------
  loadGames();
  const urlRoom = new URLSearchParams(location.search).get("room");
  if (urlRoom) connect(urlRoom.trim().toUpperCase(), null);
})();
