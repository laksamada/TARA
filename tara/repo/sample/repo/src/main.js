import { add, clear, readCart, useVoucher } from "./cart.js";
import { checkout } from "./checkout.js";
import { PRODUCTS } from "./products.js";

const list = document.querySelector("#products");
const items = document.querySelector("#cart");
const status = document.querySelector("#status");
const money = value => "Rp" + value.toLocaleString("id-ID");

function show() {
  items.replaceChildren(...readCart().items.map(item => {
    const row = document.createElement("li");
    row.textContent = `${item.quantity} × ${item.name}, ${money(item.price * item.quantity)}`;
    return row;
  }));
}

for (const item of PRODUCTS) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = `${item.name}, ${money(item.price)}`;
  button.addEventListener("click", () => { add(item.id); show(); });
  list.append(button);
}

document.querySelector("#voucher").addEventListener("change", event => {
  const known = useVoucher(event.target.value);
  status.textContent = known || !event.target.value ? "" : "Kode voucher tidak dikenal.";
});

document.querySelector("#pay").addEventListener("click", async () => {
  status.textContent = "";
  const cart = readCart();
  const order = { ...checkout(cart), voucher: cart.voucher?.code ?? null };
  const reply = await fetch("/api/orders", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(order),
  });
  if (!reply.ok) {
    status.textContent = "Pesanan belum tersimpan. Coba lagi.";
    return;
  }
  const { number, total } = await reply.json();
  clear();
  show();
  status.textContent = `Pesanan ${number} diterima. Total ${money(total)}.`;
});
