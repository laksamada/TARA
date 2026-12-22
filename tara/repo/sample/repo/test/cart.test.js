import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { add, clear, readCart, useVoucher } from "../src/cart.js";

beforeEach(clear);

test("the same product is counted once with a larger quantity", () => {
  add("gelas");
  add("gelas");
  assert.deepEqual(readCart().items, [{ id: "gelas", name: "Gelas keramik", price: 45000, quantity: 2 }]);
});

test("a known voucher travels with the cart", () => {
  assert.equal(useVoucher(" hemat10 "), true);
  assert.deepEqual(readCart().voucher, { code: "HEMAT10", percent: 10 });
});

test("an unknown voucher is ignored", () => {
  assert.equal(useVoucher("GRATIS"), false);
  assert.equal(readCart().voucher, null);
});
