// Teclado próprio na tela: manda as teclas direto, sem a autocorreção do iPhone.
import { keysym } from "./keys.js";

const MODS = { ctrl: 0xffe3, alt: 0xffe9, win: 0xffeb };
const DOUBLE_TAP_MS = 400;

const SPECIAL = {
  bksp: ["⌫", 0xff08], enter: ["Enter", 0xff0d], space: ["espaço", 0x20], esc: ["Esc", 0xff1b],
  tab: ["Tab", 0xff09], del: ["Del", 0xffff], home: ["Home", 0xff50], end: ["End", 0xff57],
  pgup: ["PgUp", 0xff55], pgdn: ["PgDn", 0xff56], numlock: ["NumLk", 0xff7f],
  left: ["←", 0xff51], up: ["↑", 0xff52], right: ["→", 0xff53], down: ["↓", 0xff54],
};
for (let n = 1; n <= 12; n++) SPECIAL[`f${n}`] = [`F${n}`, 0xffbd + n];

const LABELS = {
  shift: "⇧", ctrl: "Ctrl", alt: "Alt", win: "Win",
  "mode:abc": "ABC", "mode:num": "123", "mode:sym": "#+=", "mode:fn": "Fn",
};

export const LAYOUTS = {
  abc: [
    [..."1234567890"],
    [..."qwertyuiop"],
    [..."asdfghjklç"],
    ["shift", ..."zxcvbnm,.", "bksp"],
    ["mode:num", "mode:sym", "ctrl", "alt", "win", "space", "enter"],
  ],
  num: [
    ["1", "2", "3"],
    ["4", "5", "6"],
    ["7", "8", "9"],
    ["tab", "0", "bksp"],
    ["mode:abc", "mode:sym", "space", "enter"],
  ],
  sym: [
    [..."!@#$%&*()-"],
    ["_", "=", "+", "/", "?", ";", ":", "'", "\"", "\\"],
    [..."[]{}<>|~^`"],
    [..."áãâàéêíóõú"],
    ["mode:abc", "mode:fn", "´", "¨", "space", "bksp", "enter"],
  ],
  fn: [
    ["esc", "tab", "del", "home", "end", "pgup", "pgdn", "numlock"],
    ["f1", "f2", "f3", "f4", "f5", "f6"],
    ["f7", "f8", "f9", "f10", "f11", "f12"],
    ["ctrl", "alt", "win", "left", "up", "down", "right"],
    ["mode:abc", "mode:num", "mode:sym", "bksp", "enter"],
  ],
};

export function createKeyboard({ send }) {
  let mode = "abc";
  let shift = "off"; // off | once | lock
  let lastShift = -Infinity;
  const mods = new Set();

  const shifted = (char) => (shift === "off" ? char : char.toUpperCase());

  function tap(id, time = Date.now()) {
    if (id.startsWith("mode:")) {
      mode = id.slice(5);
    } else if (id === "shift") {
      const quick = time - lastShift < DOUBLE_TAP_MS;
      shift = shift === "once" && quick ? "lock" : shift === "off" ? "once" : "off";
      lastShift = time;
    } else if (id in MODS) {
      if (mods.has(id)) mods.delete(id);
      else mods.add(id);
    } else {
      const sym = id in SPECIAL ? SPECIAL[id][1] : keysym(shifted(id));
      send([...["ctrl", "alt", "win"].filter((m) => mods.has(m)).map((m) => MODS[m]), sym]);
      mods.clear();
      if (shift === "once") shift = "off";
    }
  }

  return {
    tap,
    state: () => ({ mode, shift, mods: [...mods] }),
    label: (id) => LABELS[id] ?? SPECIAL[id]?.[0] ?? (id.length === 1 ? shifted(id) : null),
    rows: () => LAYOUTS[mode],
  };
}
