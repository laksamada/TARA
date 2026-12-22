import { product, VOUCHERS } from "./products.js";

const quantities = new Map();
let code = "";

export function add(id, quantity = 1) {
  if (!product(id)) throw new Error(`Unknown product: ${id}`);
  quantities.set(id, (quantities.get(id) ?? 0) + quantity);
}

export function useVoucher(value) {
  code = value.trim().toUpperCase();
  return code in VOUCHERS;
}

export function clear() {
  quantities.clear();
  code = "";
}

/** The voucher is null when none is used or the code is unknown. */
export function readCart() {
  const items = [...quantities].map(([id, quantity]) => ({ ...product(id), quantity }));
  const voucher = code in VOUCHERS ? { code, percent: VOUCHERS[code] } : null;
  return { items, voucher };
}
