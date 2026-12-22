import { product, VOUCHERS } from "../src/products.js";

const orders = [];

export class InvalidOrder extends Error {}

/** Prices and totals from the browser are never trusted. */
export function place({ items, voucher, total }) {
  if (!Array.isArray(items) || items.length === 0) throw new InvalidOrder("Keranjang kosong.");
  let subtotal = 0;
  for (const { id, quantity } of items) {
    const found = product(id);
    if (!found || !Number.isInteger(quantity) || quantity < 1 || quantity > 99) throw new InvalidOrder("Isi keranjang tidak sesuai.");
    subtotal += found.price * quantity;
  }
  const percent = Object.hasOwn(VOUCHERS, voucher ?? "") ? VOUCHERS[voucher] : 0;
  const expected = subtotal - Math.round(subtotal * percent / 100);
  if (total !== expected) throw new InvalidOrder("Total berubah. Muat ulang halaman.");
  const order = { number: `T-${String(orders.length + 1).padStart(4, "0")}`, items, total: expected };
  orders.push(order);
  return order;
}
