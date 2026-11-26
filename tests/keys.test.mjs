import { test } from "node:test";
import assert from "node:assert/strict";
import { keysym, diffText, SHORTCUTS } from "../static/keys.js";

test("keysym", () => {
  assert.equal(keysym("a"), 0x61);
  assert.equal(keysym("ç"), 0xe7);
  assert.equal(keysym("€"), 0x010020ac);
  assert.equal(keysym("\n"), 0xff0d);
  assert.equal(keysym("\t"), 0xff09);
});

test("diffText: autocorreção, acentos e emoji", () => {
  assert.deepEqual(diffText("teh", "the"), { backspaces: 2, insert: "he" });
  assert.deepEqual(diffText("", "ação"), { backspaces: 0, insert: "ação" });
  assert.deepEqual(diffText("oi", "o"), { backspaces: 1, insert: "" });
  // um emoji é um caractere só: um Backspace no PC
  assert.deepEqual(diffText("a😀", "a"), { backspaces: 1, insert: "" });
});

test("atalhos", () => {
  assert.deepEqual(SHORTCUTS.lock.combo, [0xffeb, 0x6c]);
  assert.equal(SHORTCUTS.camera.run, "microsoft.windows.camera:");
  assert.equal(SHORTCUTS.claude.run, "wt claude");
});
