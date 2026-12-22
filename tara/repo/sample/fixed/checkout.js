/** Turns a cart into the order that is sent when someone presses "Bayar". Amounts are whole rupiah. */
export function checkout(cart) {
  const items = cart.items.map(({ id, quantity }) => ({ id, quantity }));
  const subtotal = cart.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
  const discount = Math.round(subtotal * (cart.voucher?.percent ?? 0) / 100);
  return { items, subtotal, discount, total: subtotal - discount };
}
