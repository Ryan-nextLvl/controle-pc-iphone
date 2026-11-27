import RFB from "./novnc/core/rfb.js";
import { KEY, SHORTCUTS, diffText, keysym } from "./keys.js";
import { attachZoom } from "./gestures.js";
import { createPasskey, usePasskey } from "./passkey.js";

const $ = (id) => document.getElementById(id);
const RETRY_DELAYS = [1, 2, 4];
const PADDING = "________"; // dá ao Backspace do iPhone o que apagar

let rfb = null;
let socket = null;
let attempts = 0;
let timer = null;
let hiddenAt = 0;
let ctrlHeld = false;
let typed = PADDING;

const resetZoom = attachZoom($("viewport"), $("screen"));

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
  resetZoom();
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
  rfb.qualityLevel = 5;
  rfb.compressionLevel = 6;
  rfb.showDotCursor = true;
  rfb.focusOnClick = false; // tocar na tela não pode fechar o teclado do iPhone
  rfb.addEventListener("connect", () => { attempts = 0; status(""); });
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

const keyboard = $("keyboard");

function resetKeyboard() {
  keyboard.value = typed = PADDING;
  keyboard.setSelectionRange(PADDING.length, PADDING.length);
}

keyboard.addEventListener("focus", resetKeyboard);
keyboard.addEventListener("input", () => {
  const { backspaces, insert } = diffText(typed, keyboard.value);
  typed = keyboard.value;
  for (let i = 0; i < backspaces; i++) press(KEY.backspace);
  typeText(insert);
  if (insert.includes("\n") || typed.length < 2 || typed.length > 200) resetKeyboard();
});

// Botões da barra não podem roubar o foco, senão o teclado do iPhone fecha.
$("bar").addEventListener("mousedown", (event) => event.preventDefault());

$("bar").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.key) {
    press(KEY[button.dataset.key]);
    resetKeyboard(); // o cursor no PC mudou de lugar
  } else if (button.id === "ctrl") {
    setCtrl(!ctrlHeld);
  } else if (button.id === "toggle-keyboard") {
    if (document.activeElement === keyboard) keyboard.blur();
    else keyboard.focus();
  } else if (button.id === "open-paste") {
    keyboard.blur();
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

$("menu").addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  $("menu").hidden = true;
  if (button.id === "cad") rfb?.sendCtrlAltDel();
  else if (button.id === "logout") {
    try { await fetch("/api/logout", { method: "POST" }); } catch { /* sem rede: sai assim mesmo */ }
    showLogin();
  } else runShortcut(button.dataset.shortcut);
});

// O teclado do iPhone cobre a página: encolhemos o app para a barra ficar visível.
window.visualViewport?.addEventListener("resize", () => {
  document.documentElement.style.setProperty("--height", `${window.visualViewport.height}px`);
  window.scrollTo(0, 0);
});

fetch("/api/session").then(
  (response) => (response.status === 204 ? showControl() : showLogin()),
  () => showLogin("Sem conexão com o PC."),
);
