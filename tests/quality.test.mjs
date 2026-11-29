import { test } from "node:test";
import assert from "node:assert/strict";
import { QUALITY, pickQuality } from "../static/quality.js";

test("três níveis, do mais leve ao mais nítido", () => {
  assert.deepEqual(Object.keys(QUALITY), ["rapida", "equilibrada", "nitida"]);
  assert.ok(QUALITY.rapida.quality < QUALITY.equilibrada.quality);
  assert.ok(QUALITY.equilibrada.quality < QUALITY.nitida.quality);
  for (const { quality, compression } of Object.values(QUALITY)) {
    assert.ok(quality >= 0 && quality <= 9 && compression >= 0 && compression <= 9);
  }
});

test("Equilibrada mantém o que o app usava antes", () => {
  assert.deepEqual(QUALITY.equilibrada, { label: "Equilibrada", quality: 5, compression: 6 });
});

test("valor salvo inválido ou ausente volta para Equilibrada", () => {
  assert.equal(pickQuality("nitida"), "nitida");
  for (const saved of [null, undefined, "", "ultra", "__proto__", "toString"]) {
    assert.equal(pickQuality(saved), "equilibrada");
  }
});
