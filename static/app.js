import RFB from "./novnc/core/rfb.js";
import { KEY, SHORTCUTS, keysym } from "./keys.js";
import { createKeyboard } from "./softkeys.js";
import { QUALITY, pickQuality } from "./quality.js";
import { attachZoom } from "./gestures.js";
import { createPasskey, usePasskey } from "./passkey.js";
import { createTrackpad } from "./trackpad.js";

const $ = (id) => document.getElementById(id);
const RETRY_DELAYS = [1, 2, 4];

let rfb = null;
let socket = null;
let attempts = 0;
let timer = null;
let hiddenAt = 0;
let ctrlHeld = false;

const view = attachZoom($("viewport"), $("screen"));

// ---------- acesso ----------

function showLogin(message = "") {
  disconnect();
  $("control").hidden = true;
  $("login").hidden = false;
  $("menu").hidden = true;
  $("paste").hidden = true;
  $("paste-text").value = "";
  $("login-message").textContent = message;
}

function showControl() {
  $("login").hidden = true;
  $("control").hidden = false;
  attempts = 0;
  view.reset();
  connect();
}

function busy(on) {
  $("login-button").disabled = $("enroll-button").disabled = on;
}

function countdown(seconds, message) {
  busy(seconds > 0);
  $("login-message").textContent = seconds > 0 ? `${message} Aguarde ${seconds} s.` : message;
  if (seconds > 0) setTimeout(() => countdown(seconds - 1, message), 1000);
}

const post = (path, body) =>
  fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

function refused(response, message) {
  const wait = Number(response.headers.get("Retry-After") ?? 0);
  if (response.status === 429) countdown(wait, "Muitas tentativas.");
  else if (response.status === 401) countdown(wait, message);
  else countdown(0, "Não foi possível entrar.");
}

// Cadastro e entrada têm o mesmo formato: pedir o desafio, Face ID, devolver a assinatura.
async function faceId(path, extra, sign, message) {
  busy(true);
  $("login-message").textContent = "";
  try {
    let response = await post(`${path}/options`, extra);
    if (!response.ok) return refused(response, message);
    const credential = await sign(await response.json());
    response = await post(path, { ...extra, credential });
    if (!response.ok) return refused(response, message);
    $("code").value = "";
    busy(false);
    showControl();
  } catch (error) {
    // NotAllowedError: a pessoa cancelou o Face ID ou o iOS recusou.
    countdown(0, error.name === "NotAllowedError" ? "Face ID cancelado." : "Não foi possível usar o Face ID.");
  }
}

$("login-button").addEventListener("click", () =>
  faceId("/api/login", {}, usePasskey, "Este iPhone não está cadastrado ou não foi reconhecido."));

$("enroll-form").addEventListener("submit", (event) => {
  event.preventDefault();
  faceId("/api/enroll", { code: $("code").value }, createPasskey, "Código errado ou vencido.");
});

// ---------- tela do PC ----------

function status(message, retry = false) {
  $("status").hidden = !message;
  $("status-text").textContent = message;
  $("retry").hidden = !retry;
}

function disconnect() {
  clearTimeout(timer);
  const old = rfb;
  rfb = socket = null;
  try { old?.disconnect(); } catch { /* já estava fechado */ }
  $("screen").replaceChildren();
  $("cursor").toggleAttribute("hidden", true); // SVG não tem a propriedade .hidden
  trackpad.cancel();
}

function connect() {
  disconnect();
  status("Conectando…");
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/ws`);
  ws.binaryType = "arraybuffer";
  socket = ws;
  // O evento do noVNC não informa o código de fechamento; lemos direto do WebSocket.
  ws.addEventListener("close", (event) => closed(ws, event.code));
  rfb = new RFB($("screen"), ws);
  rfb.scaleViewport = true;
  applyQuality();
  rfb.showDotCursor = true;
  rfb.focusOnClick = false; // tocar na tela não pode fechar o teclado do iPhone
  rfb.addEventListener("connect", () => {
    attempts = 0;
    status("");
    requestAnimationFrame(() => drawCursor());
  });
}

function closed(ws, code) {
  if (ws !== socket) return; // conexão antiga, já substituída
  socket = null;
  if (code === 4401) showLogin("Sua sessão terminou. Entre de novo.");
  else if (code === 4502) status("A tela do PC não está disponível.", true);
  else if (code === 4403) status("Endereço não autorizado.");
  else if (attempts < RETRY_DELAYS.length) {
    status("Reconectando…");
    timer = setTimeout(connect, RETRY_DELAYS[attempts++] * 1000);
  } else status("A conexão caiu.", true);
}

async function resume(reconnect) {
  let response;
  try {
    response = await fetch("/api/session");
  } catch {
    status("Sem conexão com o PC.", true);
    return;
  }
  if (response.status !== 204) showLogin("Sua sessão terminou. Entre de novo.");
  else if (reconnect || socket?.readyState !== WebSocket.OPEN) {
    attempts = 0;
    connect();
  }
}

$("retry").addEventListener("click", () => resume(true));

document.addEventListener("visibilitychange", () => {
  if (document.hidden) hiddenAt = Date.now();
  // Depois de um tempo parado o iOS pode deixar a conexão morta com cara de aberta.
  else if (!$("control").hidden) resume(Date.now() - hiddenAt > 5000);
});

// ---------- modo mouse ----------

const canvas = () => $("screen").querySelector("canvas");

const trackpad = createTrackpad({
  // largura e altura do canvas são as da tela do PC; o CSS só muda como ela aparece
  size: () => canvas() ?? { width: 1, height: 1 },
  scale: () => (canvas()?.getBoundingClientRect().width || 1) / (canvas()?.width || 1),
  send(x, y, mask) {
    // O noVNC não oferece envio de mouse por coordenada; usamos a função interna da versão copiada (1.7.0).
    if (rfb && canvas()) RFB.messages.pointerEvent(rfb._sock, x, y, mask);
    drawCursor(true);
  },
  zoom(factor, x, y) {
    view.zoomBy(factor, x, y);
    drawCursor();
  },
});

function drawCursor(follow = false) {
  const screen = canvas();
  const show = !$("pad").hidden && !!screen && screen.width > 1;
  $("cursor").toggleAttribute("hidden", !show);
  if (!show) return;
  const [x, y] = trackpad.position();
  const point = () => {
    const box = screen.getBoundingClientRect();
    return [box.left + (x * box.width) / screen.width, box.top + (y * box.height) / screen.height];
  };
  if (follow) view.reveal(...point());
  const [left, top] = point();
  const stage = $("stage").getBoundingClientRect();
  $("cursor").style.transform = `translate(${left - stage.left}px, ${top - stage.top}px)`;
}

const touches = (list) => Array.from(list, (t) => ({ id: t.identifier, x: t.clientX, y: t.clientY }));
for (const [name, handle] of [
  ["touchstart", (e) => trackpad.start(touches(e.changedTouches), e.timeStamp)],
  ["touchmove", (e) => trackpad.move(touches(e.changedTouches))],
  ["touchend", (e) => trackpad.end(touches(e.targetTouches), e.timeStamp)],
  ["touchcancel", () => trackpad.cancel()],
]) {
  $("pad").addEventListener(name, (event) => { event.preventDefault(); handle(event); }, { passive: false });
}

function setPad(on) {
  trackpad.cancel();
  $("pad").hidden = !on;
  $("toggle-pad").setAttribute("aria-pressed", String(on));
  localStorage.setItem("mouse", on ? "1" : "0");
  drawCursor();
}

// Ligado por padrão em telas de toque.
setPad((localStorage.getItem("mouse") ?? (matchMedia("(pointer: coarse)").matches ? "1" : "0")) === "1");

// ---------- teclado ----------

function press(...keys) {
  if (!rfb) return;
  if (ctrlHeld) {
    keys = [KEY.ctrl, ...keys];
    setCtrl(false);
  }
  for (const key of keys) rfb.sendKey(key, null, true);
  for (const key of keys.reverse()) rfb.sendKey(key, null, false);
}

function typeText(text) {
  for (const char of text.replace(/\r\n/g, "\n")) {
    // com Ctrl preso, Ctrl+C e não Ctrl+Shift+C
    press(keysym(ctrlHeld ? char.toLowerCase() : char));
  }
}

function setCtrl(on) {
  ctrlHeld = on;
  $("ctrl").setAttribute("aria-pressed", String(on));
}

// Teclado próprio: cada toque vira tecla na hora, sem autocorreção nem adivinhação do iPhone.
const softKeys = createKeyboard({ send: (keys) => press(...keys) });
const REPEAT_DELAY = 450;
const REPEAT_EVERY = 70;
let repeat = null;

function drawKeys() {
  const { mode, shift, mods } = softKeys.state();
  $("keys").dataset.mode = mode;
  $("keys").replaceChildren(...softKeys.rows().map((row) => {
    const line = document.createElement("div");
    line.className = "key-row";
    for (const id of row) {
      const key = document.createElement("button");
      key.type = "button";
      key.dataset.id = id;
      key.textContent = softKeys.label(id);
      if (id.length > 1) key.classList.add(id.startsWith("mode:") ? "mode" : "wide");
      if (id === "space") key.classList.add("space");
      if ((id === "shift" && shift !== "off") || mods.includes(id)) key.classList.add("on");
      if (id === "shift" && shift === "lock") key.classList.add("locked");
      line.append(key);
    }
    return line;
  }));
}

function stopRepeat() {
  clearTimeout(repeat);
  clearInterval(repeat);
  repeat = null;
  $("keys").querySelector(".down")?.classList.remove("down");
}

// pointerdown responde na hora (o click do iOS chega atrasado e some em toques rápidos)
$("keys").addEventListener("pointerdown", (event) => {
  const key = event.target.closest("button");
  if (!key) return;
  event.preventDefault();
  stopRepeat();
  key.classList.add("down");
  const id = key.dataset.id;
  softKeys.tap(id, event.timeStamp);
  if (id === "bksp" || ["left", "right", "up", "down"].includes(id)) {
    repeat = setTimeout(() => { repeat = setInterval(() => softKeys.tap(id), REPEAT_EVERY); }, REPEAT_DELAY);
  } else {
    setTimeout(drawKeys, 90); // deixa ver a tecla acesa antes de redesenhar
  }
});
for (const name of ["pointerup", "pointercancel", "pointerleave"]) $("keys").addEventListener(name, stopRepeat);

function showKeys(on) {
  stopRepeat();
  $("keys").hidden = !on;
  $("toggle-keyboard").setAttribute("aria-pressed", String(on));
  if (on) drawKeys();
  requestAnimationFrame(() => drawCursor(true));
}

$("bar").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.key) {
    press(KEY[button.dataset.key]);
  } else if (button.id === "ctrl") {
    setCtrl(!ctrlHeld);
  } else if (button.id === "toggle-keyboard") {
    showKeys($("keys").hidden);
  } else if (button.id === "toggle-pad") {
    setPad($("pad").hidden);
  } else if (button.id === "open-paste") {
    $("paste").hidden = false;
    $("paste-text").focus();
  } else if (button.id === "open-menu") {
    $("menu").hidden = !$("menu").hidden;
  }
});

function closePaste() {
  $("paste-text").value = "";
  $("paste").hidden = true;
}

$("paste-send").addEventListener("click", () => {
  typeText($("paste-text").value);
  closePaste();
});
$("paste-cancel").addEventListener("click", closePaste);

// ---------- menu ----------

const pause = (ms) => new Promise((done) => setTimeout(done, ms));

async function runShortcut(name) {
  const shortcut = SHORTCUTS[name];
  setCtrl(false);
  if (shortcut.combo) {
    press(...shortcut.combo);
    return;
  }
  const target = rfb;
  press(KEY.win, keysym("r"));
  await pause(500); // a caixa Executar demora a abrir
  if (rfb !== target) return;
  typeText(shortcut.run);
  press(KEY.enter);
}

// ---------- qualidade ----------

let quality = pickQuality(localStorage.getItem("quality"));

function applyQuality() {
  for (const button of document.querySelectorAll("[data-quality]")) {
    button.setAttribute("aria-pressed", String(button.dataset.quality === quality));
  }
  if (!rfb) return;
  // o noVNC avisa o VNC na hora; as próximas imagens já vêm no novo nível
  rfb.qualityLevel = QUALITY[quality].quality;
  rfb.compressionLevel = QUALITY[quality].compression;
}

function setQuality(name) {
  quality = pickQuality(name);
  localStorage.setItem("quality", quality);
  applyQuality();
}

applyQuality();

$("menu").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.quality) {
    setQuality(button.dataset.quality); // menu fica aberto para ver a escolha
    return;
  }
  $("menu").hidden = true;
  if (button.id === "cad") rfb?.sendCtrlAltDel();
  else if (button.id === "logout") {
    try { await fetch("/api/logout", { method: "POST" }); } catch { /* sem rede: sai assim mesmo */ }
    showLogin();
  } else runShortcut(button.dataset.shortcut);
});

// O teclado do iPhone cobre a página: encolhemos o app para a barra ficar visível.
// O iOS também desliza a área visível (offsetTop): o app precisa acompanhar.
function fit() {
  const visible = window.visualViewport;
  document.documentElement.style.setProperty("--height", `${visible.height}px`);
  document.documentElement.style.setProperty("--top", `${visible.offsetTop}px`);
  requestAnimationFrame(() => drawCursor(true));
}
window.visualViewport?.addEventListener("resize", fit);
window.visualViewport?.addEventListener("scroll", fit);

fetch("/api/session").then(
  (response) => (response.status === 204 ? showControl() : showLogin()),
  () => showLogin("Sem conexão com o PC."),
);
