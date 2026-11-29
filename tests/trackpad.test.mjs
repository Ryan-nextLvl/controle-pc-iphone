import { test } from "node:test";
import assert from "node:assert/strict";
import { createTrackpad } from "../static/trackpad.js";

function setup() {
  const sent = [];
  const zooms = [];
  let hold = null;
  const pad = createTrackpad({
    size: () => ({ width: 1920, height: 1080 }),
    scale: () => 0.5, // 1 px do dedo = 0,5 px na tela do celular por px do PC
    send: (x, y, mask) => sent.push([x, y, mask]),
    zoom: (factor) => zooms.push(factor),
    setTimeout: (fn) => (hold = fn),
    clearTimeout: () => (hold = null),
  });
  const f = (id, x, y) => ({ id, x, y });
  return { pad, sent, zooms, f, holdNow: () => hold?.() };
}

test("arrastar move o cursor a partir de onde ele está, sem clicar", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.move([f(1, 120, 100)]);
  pad.end([], 500);
  assert.deepEqual(sent.at(-1), [1000, 540, 0]); // do centro (960) + 20 px do dedo / 0,5
  assert.ok(sent.every(([, , mask]) => mask === 0));
});

test("o cursor não sai da tela do PC", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.move([f(1, 9000, -9000)]);
  assert.deepEqual(sent.at(-1), [1919, 0, 0]);
});

test("toque rápido clica onde o cursor está, não onde o dedo tocou", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 10, 10)], 0);
  pad.end([], 120);
  assert.deepEqual(sent, [[960, 540, 1], [960, 540, 0]]);
});

test("segurar parado prende o botão para arrastar", () => {
  const { pad, sent, f, holdNow } = setup();
  pad.start([f(1, 100, 100)], 0);
  holdNow();
  pad.move([f(1, 110, 100)]);
  pad.end([], 900);
  assert.deepEqual(sent, [[960, 540, 1], [980, 540, 1], [980, 540, 0]]);
});

test("toque com dois dedos é clique direito", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.start([f(2, 150, 100)], 20);
  pad.end([f(2, 150, 100)], 120);
  pad.end([], 130);
  assert.deepEqual(sent, [[960, 540, 4], [960, 540, 0]]);
});

test("dois dedos para baixo rolam, sem mexer o cursor depois", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100), f(2, 150, 100)], 0);
  pad.move([f(1, 100, 150), f(2, 150, 150)]);
  assert.deepEqual(sent, [[960, 540, 8], [960, 540, 0], [960, 540, 8], [960, 540, 0]]);
  pad.end([f(2, 150, 150)], 600);
  pad.move([f(2, 300, 300)]);
  pad.end([], 700);
  assert.equal(sent.length, 4);
});

test("pinça amplia sem rolar nem clicar", () => {
  const { pad, sent, zooms, f } = setup();
  pad.start([f(1, 100, 100), f(2, 200, 100)], 0);
  pad.move([f(1, 50, 100), f(2, 250, 100)]);
  pad.end([], 100);
  assert.deepEqual(zooms, [2]);
  assert.deepEqual(sent, []);
});

test("toque interrompido pelo iOS solta o botão", () => {
  const { pad, sent, f, holdNow } = setup();
  pad.start([f(1, 100, 100)], 0);
  holdNow();
  pad.cancel();
  assert.deepEqual(sent.at(-1), [960, 540, 0]);
});

test("o cursor anda desde o primeiro pixel, sem zona morta nem pulo", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.move([f(1, 102, 100)]);
  assert.deepEqual(sent, [[964, 540, 0]]);
  pad.move([f(1, 104, 100)]);
  assert.deepEqual(sent.at(-1), [968, 540, 0]);
});

test("toque com o dedo tremendo clica onde o toque começou", () => {
  const { pad, sent, f } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.move([f(1, 103, 101)]);
  pad.end([], 150);
  assert.deepEqual(sent.slice(-2), [[960, 540, 1], [960, 540, 0]]);
});

test("segurar com o dedo tremendo prende o botão onde o toque começou", () => {
  const { pad, sent, f, holdNow } = setup();
  pad.start([f(1, 100, 100)], 0);
  pad.move([f(1, 102, 101)]);
  holdNow();
  assert.deepEqual(sent.at(-1), [960, 540, 1]);
});
