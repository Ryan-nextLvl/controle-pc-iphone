// Tradução de texto e atalhos para keysyms do X11, que é o que o VNC entende.
export const KEY = {
  backspace: 0xff08, tab: 0xff09, enter: 0xff0d, esc: 0xff1b,
  left: 0xff51, up: 0xff52, right: 0xff53, down: 0xff54,
  ctrl: 0xffe3, win: 0xffeb,
};

export function keysym(char) {
  if (char === "\n" || char === "\r") return KEY.enter;
  if (char === "\t") return KEY.tab;
  // O TightVNC no teclado ABNT2 transforma o 6 comum em "¨6"; o 6 do teclado numérico chega certo.
  // Exige NumLock ligado (o instalador liga na tela de login).
  if (char === "6") return 0xffb6;
  const code = char.codePointAt(0);
  return code <= 0xff ? code : 0x01000000 + code;
}

// O iPhone reescreve palavras (autocorreção, acentos, ditado): mandamos só a diferença.
export function diffText(before, after) {
  const a = Array.from(before);
  const b = Array.from(after);
  let same = 0;
  while (same < a.length && same < b.length && a[same] === b[same]) same++;
  return { backspaces: a.length - same, insert: b.slice(same).join("") };
}

// combo: teclas apertadas juntas. run: texto digitado na caixa Executar (Win+R).
export const SHORTCUTS = {
  lock: { combo: [KEY.win, 0x6c] },
  camera: { run: "microsoft.windows.camera:" },
  claude: { run: "wt claude" },
};
