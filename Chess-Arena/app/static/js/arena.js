"use strict";

const root = document.querySelector("#arena");
const mode = root.dataset.mode;
const user = Number(root.dataset.user);
const ar = document.documentElement.lang === "ar";
const tr = (arabic, english) => ar ? arabic : english;
const csrf = document.querySelector('meta[name="csrf"]').content;
const board = document.querySelector("#board");
const status = document.querySelector("#status");
const setup = document.querySelector("#setup");
const promotion = document.querySelector("#promotion");
const files = "abcdefgh";
const startingPieces = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR";
let game, replay, selected, flipped = false, busy = false, socket, clockAt = 0;
let engineTimer, highlighted, currentId, generation = 0;

const errors = {
    forbidden: tr("لا تملك صلاحية هذا الإجراء.", "You do not have permission for this action."),
    wrong_turn: tr("انتظر دورك.", "Wait for your turn."),
    stale_game: tr("تغيّرت حالة المباراة. حاول مرة أخرى.", "The game changed. Try again."),
    illegal_move: tr("حركة غير قانونية.", "Illegal move."),
    room_unavailable: tr("الغرفة غير متاحة.", "Room unavailable."),
    not_found: tr("المباراة غير متاحة.", "Game unavailable."),
    invalid_pgn: tr("تعذر قراءة ملف PGN.", "Could not read the PGN."),
    engine_busy: tr("المحرك مشغول. جارٍ إعادة المحاولة.", "Engine busy. Retrying."),
    too_many_requests: tr("طلبات كثيرة. انتظر قليلاً.", "Too many requests. Wait a moment.")
};

async function api(path, body) {
    const options = body === undefined ? {} : {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRFToken": csrf},
        body: JSON.stringify(body)
    };
    const response = await fetch("/api/v1" + path, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error);
    return payload;
}

function report(error) {
    status.textContent = errors[error.message] || tr("تعذر تنفيذ الطلب.", "Could not complete the request.");
}

function remember(next) {
    generation++;
    busy = false;
    currentId = next.id;
    game = undefined;
    replay = selected = highlighted = undefined;
    localStorage.setItem("arena-game-" + mode, currentId);
    if (mode === "online") {
        history.replaceState(null, "", "/play/online?game=" + encodeURIComponent(currentId));
    }
    flipped = mode === "computer" && next.human === "b" || mode === "online" && next.black === user;
    accept(next);
}

function accept(next) {
    if (next.id !== currentId || game && next.version < game.version) return;
    if (replay && next.version !== game?.version) replay = undefined;
    game = next;
    clockAt = performance.now();
    if (document.querySelector("#auto-flip")?.checked) flipped = game.turn === "b";
    draw();
    clearTimeout(engineTimer);
    engineTimer = setTimeout(computerTurn, 100);
}

function expanded(fen) {
    return fen.replaceAll("/", "").replace(/[1-8]/g, n => ".".repeat(Number(n)));
}

function canMove() {
    if (!game || replay || busy || game.result || !game.ready) return false;
    if (mode === "computer") return game.turn === game.human;
    return mode !== "online" || user === (game.turn === "w" ? game.white : game.black);
}

function drawBoard() {
    const view = replay || game;
    const pieces = expanded(view?.pieces || startingPieces);
    const previousFocus = document.activeElement?.dataset.square;
    const fragment = document.createDocumentFragment();
    for (let index = 0; index < 64; index++) {
        const squareIndex = flipped ? 63 - index : index;
        const row = Math.floor(squareIndex / 8), col = squareIndex % 8;
        const coordinate = files[col] + (8 - row);
        const piece = pieces[squareIndex];
        const tile = document.createElement("button");
        tile.className = "square" + ((row + col) % 2 ? " dark" : "");
        tile.dataset.square = coordinate;
        tile.setAttribute("aria-label", coordinate);
        if (view?.last?.slice(0, 2) === coordinate || view?.last?.slice(2, 4) === coordinate) tile.classList.add("last");
        if (view?.check === coordinate) tile.classList.add("check");
        if (selected === coordinate || highlighted?.slice(0, 2) === coordinate) tile.classList.add("selected");
        if (highlighted?.slice(2, 4) === coordinate || selected && game?.legal.some(m => m.startsWith(selected + coordinate))) {
            tile.classList.add("legal");
        }
        if (piece !== ".") {
            const img = document.createElement("img");
            const white = piece === piece.toUpperCase();
            img.src = "/static/icons/" + (white ? "w" : "b") + piece.toLowerCase() + ".svg";
            const names = {p: tr("بيدق", "pawn"), n: tr("حصان", "knight"), b: tr("فيل", "bishop"),
                r: tr("قلعة", "rook"), q: tr("وزير", "queen"), k: tr("ملك", "king")};
            img.alt = "";
            tile.setAttribute("aria-label", coordinate + " " + (white ? tr("أبيض", "white") : tr("أسود", "black")) + " " + names[piece.toLowerCase()]);
            tile.append(img);
            img.addEventListener("dragstart", event => {
                if (!canMove() || !game.legal.some(move => move.startsWith(coordinate))) {
                    event.preventDefault();
                    return;
                }
                event.dataTransfer.setData("text/plain", coordinate);
            });
        }
        const addCoordinate = (label, css) => {
            const tag = document.createElement("span");
            tag.className = "coord " + css;
            tag.textContent = label;
            tag.setAttribute("aria-hidden", "true");
            tile.append(tag);
        };
        if (index >= 56) addCoordinate(files[col], "file");
        if (index % 8 === 0) addCoordinate(8 - row, "rank");
        tile.addEventListener("click", () => select(coordinate));
        tile.addEventListener("dragover", event => event.preventDefault());
        tile.addEventListener("drop", event => {
            event.preventDefault();
            submitMove(event.dataTransfer.getData("text/plain"), coordinate);
        });
        tile.addEventListener("keydown", event => {
            const delta = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -8, ArrowDown: 8}[event.key];
            if (delta && board.children[index + delta]) {
                event.preventDefault();
                board.children[index + delta].focus();
            }
        });
        fragment.append(tile);
    }
    board.replaceChildren(fragment);
    if (previousFocus) board.querySelector('[data-square="' + previousFocus + '"]')?.focus({preventScroll: true});
}

function draw() {
    drawBoard();
    if (!game) return;
    const turn = game.turn === "w" ? tr("دور الأبيض", "White to move") : tr("دور الأسود", "Black to move");
    const ended = {"1-0": tr("فاز الأبيض", "White wins"), "0-1": tr("فاز الأسود", "Black wins"),
        "1/2-1/2": tr("تعادل", "Draw"), "*": tr("أُلغيت المباراة", "Game canceled")};
    const reasons = {checkmate: tr("كش مات", "Checkmate"), timeout: tr("انتهى الوقت", "Time expired"),
        resignation: tr("استسلام", "Resignation"), stalemate: tr("ردب", "Stalemate")};
    status.textContent = replay ? tr("استعراض الحركات", "Reviewing moves") : game.result ?
        ended[game.result] + (reasons[game.reason] ? " · " + reasons[game.reason] : "") :
        !game.ready ? tr("في انتظار المنافس", "Waiting for opponent") :
            turn + (game.check ? " · " + tr("كش", "Check") : "");
    document.querySelector("#captured").textContent = game.captured.join(" ");
    const moveList = document.querySelector("#moves");
    moveList.replaceChildren(...game.moves.map((san, index) => {
        const item = document.createElement("li"), button = document.createElement("button");
        button.textContent = (index % 2 ? "" : Math.floor(index / 2) + ". ") + san;
        button.disabled = mode === "online" && !game.result;
        button.onclick = async () => {
            const id = currentId;
            try {
                const position = await api("/games/" + id + "?ply=" + (index + 1));
                if (id === currentId) {
                    replay = position;
                    selected = undefined;
                    draw();
                }
            } catch (error) { report(error); }
        };
        item.append(button);
        return item;
    }));
    document.querySelector("#live").disabled = !replay;
    document.querySelector("#analyze").hidden = !game.result || game.result === "*" || !game.moves.length;
    const analysis = document.querySelector("#analysis");
    analysis.hidden = analysis.dataset.game !== currentId;
    const pgn = document.querySelector("#export");
    pgn.hidden = false;
    pgn.href = "/api/v1/games/" + currentId + "/pgn";
    const ownTurn = game.turn === "w" ? game.white === user : game.black === user;
    const incoming = game.draw_by && game.draw_by !== user;
    const available = {claim: game.claim && !game.result && (mode !== "online" || ownTurn) &&
        (mode !== "computer" || game.turn === game.human),
        resign: game.ready && !game.result, offer_draw: game.ready && !game.result && !game.draw_by,
        accept_draw: incoming && !game.result, decline_draw: incoming && !game.result,
        cancel: !game.ready && !game.result, rematch: game.ready && !!game.result};
    document.querySelectorAll("[data-action]").forEach(button => {
        if (button.dataset.action === "undo") button.disabled = !game.moves.length || !!game.result || game.clocks[0] !== null;
        else button.hidden = !available[button.dataset.action];
    });
    const hint = document.querySelector("#hint");
    if (hint) hint.disabled = !canMove();
    const invite = document.querySelector("#invite");
    if (invite) {
        invite.hidden = game.ready || !!game.result;
        document.querySelector("#invite-url").value = location.origin + "/play/online?room=" + game.id;
    }
    if (game.successor && !replay) refresh(game.successor, true).catch(report);
    drawClocks();
}

function drawClocks() {
    for (const [index, color, symbol] of [[0, "white", "♔"], [1, "black", "♚"]]) {
        let seconds = game?.clocks[index];
        let value = "—";
        if (seconds != null) {
            if (game.ready && !game.result && game.turn === color[0]) {
                seconds -= (performance.now() - clockAt) / 1000;
            }
            seconds = Math.max(0, Math.ceil(seconds));
            value = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
        }
        document.querySelector("#" + color + "-clock").textContent = symbol + " " + value;
    }
}

function select(coordinate) {
    if (!canMove()) return;
    if (selected && game.legal.some(move => move.startsWith(selected + coordinate))) {
        submitMove(selected, coordinate);
    } else {
        selected = selected !== coordinate && game.legal.some(move => move.startsWith(coordinate)) ? coordinate : undefined;
        highlighted = undefined;
        drawBoard();
    }
}

async function submitMove(from, to) {
    if (!canMove()) return;
    const options = game.legal.filter(move => move.startsWith(from + to));
    if (!options.length) return;
    const id = currentId, version = game.version;
    let uci = options[0];
    busy = true;
    try {
        if (options.length > 1) {
            promotion.returnValue = "";
            const choice = new Promise(resolve => promotion.addEventListener("close", () => resolve(promotion.returnValue), {once: true}));
            promotion.showModal();
            const value = await choice;
            uci = options.find(move => move.endsWith(value) && value);
            if (!uci || id !== currentId) return;
        }
        selected = highlighted = undefined;
        const next = await api("/games/" + id + "/move", {uci, version});
        busy = false;
        accept(next);
    } catch (error) {
        report(error);
    } finally { busy = false; }
}

async function computerTurn() {
    if (mode !== "computer" || !game || game.result || game.turn === game.human || busy) return;
    const id = currentId, token = generation;
    busy = true;
    status.textContent = tr("الحاسوب يفكر…", "Computer is thinking…");
    try {
        const next = await api("/games/" + id + "/engine", {});
        if (token === generation) {
            busy = false;
            accept(next);
        }
    } catch (error) {
        if (token !== generation) return;
        report(error);
        if (["engine_busy", "stale_game"].includes(error.message)) {
            engineTimer = setTimeout(() => refresh(id).catch(report), 1200);
        }
    } finally {
        if (token === generation) busy = false;
    }
}

async function refresh(id, activate = false) {
    const token = generation;
    const next = await api("/games/" + id);
    if (token !== generation || (game && game.id === id && game.version > next.version)) return;
    if (activate && id !== currentId) remember(next);
    else if (!game || next.version !== game.version || game.clocks[0] !== null && !busy) {
        if (game && game.version === next.version) {
            game.clocks = next.clocks;
            clockAt = performance.now();
        } else accept(next);
    }
}

setup.elements.time.onchange = () => document.querySelector("#custom").hidden = setup.elements.time.value !== "custom";
setup.onsubmit = async event => {
    event.preventDefault();
    const field = new FormData(setup);
    const time = field.get("time");
    const [minutes, increment] = time === "custom" ? [Number(field.get("minutes")), Number(field.get("bonus"))] :
        time.split("+").map(Number);
    try {
        remember(await api("/games", {mode, seconds: minutes * 60, increment,
            human: field.get("human") || "w", engine: field.get("engine") || "educational",
            level: Number(field.get("level") || 3), rated: field.has("rated"),
            queue: event.submitter?.value === "queue"}));
    } catch (error) { report(error); }
};

async function join(code) {
    remember(await api("/games/" + encodeURIComponent(code.trim()) + "/join", {}));
}

const joinForm = document.querySelector("#join");
if (joinForm) {
    joinForm.onsubmit = event => {
        event.preventDefault();
        join(joinForm.elements.code.value).catch(report);
    };
    document.querySelector("#copy-invite").onclick = async () => {
        const input = document.querySelector("#invite-url");
        try { await navigator.clipboard.writeText(input.value); }
        catch { input.select(); }
    };
    socket = io({auth: {csrf}});
    socket.on("game_updated", accept);
    socket.on("connect", () => {
        if (currentId) socket.emit("reconnect_game", {id: currentId}, next => {
            if (!next.error) accept(next);
        });
    });
}

const importer = document.querySelector("#import");
if (importer) importer.onsubmit = async event => {
    event.preventDefault();
    try { remember(await api("/games/import", {pgn: importer.elements.pgn.value})); }
    catch (error) { report(error); }
};
document.querySelectorAll("[data-action]").forEach(button => {
    button.onclick = async () => {
        if (!game) return;
        try {
            const next = await api("/games/" + currentId + "/action", {action: button.dataset.action});
            accept(next);
        } catch (error) { report(error); }
    };
});

document.querySelector("#analyze").onclick = async () => {
    const id = currentId;
    try {
        const {positions} = await api("/games/" + id + "/analysis");
        if (id !== currentId) return;
        const output = document.querySelector("#analysis");
        output.dataset.game = id;
        output.hidden = false;
        output.textContent = tr("أفضلية الأبيض (بوحدة البيدق): ", "White advantage (in pawns): ") + positions.map(
            ({san, white_advantage}) => san + " " + (white_advantage > 0 ? "+" : "") + white_advantage
        ).join(" · ");
    } catch (error) { report(error); }
};

const hint = document.querySelector("#hint");
if (hint) hint.onclick = async () => {
    if (!canMove()) return;
    const id = currentId, version = game.version;
    try {
        const next = await api("/games/" + id + "/engine", {hint: true});
        if (currentId === id && game.version === version && next.hint) {
            highlighted = next.hint;
            drawBoard();
        }
    } catch (error) { report(error); }
};

document.querySelector("#flip").onclick = () => { flipped = !flipped; drawBoard(); };
document.querySelector("#live").onclick = () => { replay = undefined; draw(); };
const theme = document.querySelector("#theme");
theme.value = localStorage.getItem("arena-theme") || "gold";
board.dataset.theme = theme.value;
theme.onchange = () => {
    board.dataset.theme = theme.value;
    localStorage.setItem("arena-theme", theme.value);
};

setInterval(drawClocks, 250);
setInterval(() => {
    if (currentId && (mode === "online" || game?.clocks[0] != null) && !game?.result) refresh(currentId).catch(() => {});
}, 2500);
draw();
const params = new URLSearchParams(location.search);
const saved = (mode === "online" && params.get("game")) || localStorage.getItem("arena-game-" + mode);
if (mode === "online" && params.get("room")) join(params.get("room")).catch(report);
else if (saved && /^[\w-]{16}$/.test(saved)) refresh(saved, true).catch(report);
