import "./sample.css";
import { app, h } from "./shared";

/**
 * The page around the sample repository's src/checkout.js, which is an ES module:
 *   export function checkout(cart: Cart): { total: number }
 * When it throws, this page deliberately lets the error through. That is the bug a visitor reports.
 */
type Cart = { items: { id: string; name: string; price: number; quantity: number }[]; voucher: { code: string; percent: number } | null };

const boot = JSON.parse(app.dataset.boot!) as { site: string; script: string };
const items = [
  { id: "gelas", name: "Gelas keramik", price: 45_000, quantity: 2 },
  { id: "teh", name: "Teh melati 50 g", price: 32_000, quantity: 1 },
  { id: "nampan", name: "Nampan rotan", price: 88_000, quantity: 1 },
];
const money = (value: number) => "Rp" + value.toLocaleString("id-ID");
const voucher = h("input", { type: "checkbox", id: "voucher" });
const pay = h("button", { type: "button" }, "Bayar");
const result = h("p", { className: "result" });
result.setAttribute("role", "status");

app.replaceChildren(
  h("p", { className: "about" }, "Toko ini untuk latihan, jadi tidak ada uang yang dipakai. Klik Bayar. Kalau tidak berjalan, laporkan lewat tombol di pojok halaman."),
  h("h1", null, "Keranjang"),
  h("ul", null, ...items.map(item => h("li", null, h("span", null, item.name, h("small", null, `${item.quantity} buah`)),
    h("span", null, money(item.price * item.quantity))))),
  h("p", { className: "sum" }, h("span", null, "Jumlah"), h("strong", null, money(items.reduce((sum, item) => sum + item.price * item.quantity, 0)))),
  h("div", { className: "voucher" }, voucher, h("label", { htmlFor: "voucher" }, "Pakai voucher HEMAT10, potongan 10%")),
  pay, result);

const code = import(/* @vite-ignore */ boot.script) as Promise<{ checkout(cart: Cart): { total: number } }>;
code.then(({ checkout }) => pay.addEventListener("click", () => {
  result.textContent = "";
  const order = checkout({ items: items.map(item => ({ ...item })), voucher: voucher.checked ? { code: "HEMAT10", percent: 10 } : null });
  result.textContent = `Pesanan diterima. Total ${money(order.total)}.`;
}), () => { result.textContent = "Toko contoh belum bisa dibuka. Muat ulang halaman ini."; });
