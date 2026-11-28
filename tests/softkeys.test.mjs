import { test } from "node:test";
import assert from "node:assert/strict";
import { keysym } from "../static/keys.js";
import { createKeyboard, LAYOUTS } from "../static/softkeys.js";

function setup() {
  const sent = [];
  const kb = createKeyboard({ send: (keys) => sent.push(keys) });
  return { kb, sent };
}

test("o 6 vai pelo teclado numérico (o TightVNC transforma o 6 comum em ¨6)", () => {
  assert.equal(keysym("6"), 0xffb6);
  assert.equal(keysym("5"), 0x35);
});

test("letra simples", () => {
  const { kb, sent } = setup();
  kb.tap("a");
  assert.deepEqual(sent, [[0x61]]);
});

test("Shift vale para uma letra", () => {
  const { kb, sent } = setup();
  kb.tap("shift", 0);
  kb.tap("a");
  kb.tap("a");
  kb.tap("shift", 1000);
  kb.tap("ç");
  assert.deepEqual(sent, [[0x41], [0x61], [0xc7]]);
});

test("dois toques no Shift prendem as maiúsculas até tocar de novo", () => {
  const { kb, sent } = setup();
  kb.tap("shift", 0);
  kb.tap("shift", 200);
  assert.equal(kb.state().shift, "lock");
  kb.tap("a");
  kb.tap("b");
  kb.tap("shift", 900);
  kb.tap("c");
  assert.deepEqual(sent, [[0x41], [0x42], [0x63]]);
});

test("Ctrl, Alt e Win valem só para a próxima tecla", () => {
  const { kb, sent } = setup();
  kb.tap("ctrl");
  kb.tap("shift", 0);
  kb.tap("c");
  kb.tap("c");
  kb.tap("win");
  kb.tap("r");
  kb.tap("ctrl");
  kb.tap("alt");
  kb.tap("del");
  assert.deepEqual(sent, [[0xffe3, 0x43], [0x63], [0xffeb, 0x72], [0xffe3, 0xffe9, 0xffff]]);
});

test("tocar no modificador de novo o desliga", () => {
  const { kb, sent } = setup();
  kb.tap("ctrl");
  kb.tap("ctrl");
  kb.tap("x");
  assert.deepEqual(sent, [[0x78]]);
});

test("teclas especiais", () => {
  const { kb, sent } = setup();
  for (const id of ["bksp", "enter", "space", "esc", "tab", "f5", "f12", "left", "numlock"]) kb.tap(id);
  assert.deepEqual(sent, [[0xff08], [0xff0d], [0x20], [0xff1b], [0xff09], [0xffc2], [0xffc9], [0xff51], [0xff7f]]);
});

test("trocar de página não envia nada", () => {
  const { kb, sent } = setup();
  kb.tap("mode:num");
  assert.equal(kb.state().mode, "num");
  kb.tap("6");
  kb.tap("mode:abc");
  assert.equal(kb.state().mode, "abc");
  assert.deepEqual(sent, [[0xffb6]]);
});

test("todas as páginas existem e só usam teclas conhecidas", () => {
  const { kb } = setup();
  for (const [mode, rows] of Object.entries(LAYOUTS)) {
    for (const id of rows.flat()) {
      assert.ok(kb.label(id), `${mode}: ${id}`);
      if (id.startsWith("mode:")) assert.ok(LAYOUTS[id.slice(5)], id);
    }
  }
  for (const char of "áãâàéêíóõúç!@#$%&*()-_=+/?;:'\"\\[]{}<>|~^`") {
    assert.ok(Object.values(LAYOUTS).flat(2).includes(char), char);
  }
});
