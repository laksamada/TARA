const $ = id => document.getElementById(id)
const money = value => "Rp" + value.toLocaleString("id-ID")
const { products, cities } = await (await fetch("/api/products")).json()

const quantity = {}
for (const { id, name, price, quantity: start } of products) {
  const row = document.createElement("li")
  const label = Object.assign(document.createElement("label"), { htmlFor: id, textContent: name })
  label.append(Object.assign(document.createElement("small"), { textContent: money(price) }))
  quantity[id] = Object.assign(document.createElement("input"), { type: "number", id, min: 0, max: 20, value: start })
  row.append(label, quantity[id])
  $("items").append(row)
}
$("city").append(...cities.map(city => new Option(city)))

const cart = () => products.map(({ id, price }) => ({ id, price, quantity: Math.trunc(Number(quantity[id].value)) || 0 }))
const show = () => { $("sum").textContent = money(cart().reduce((sum, item) => sum + item.price * item.quantity, 0)) }
$("cart").addEventListener("input", show)
show()

$("cart").addEventListener("submit", async event => {
  event.preventDefault()
  $("result").textContent = "Mengirim pesanan..."
  const response = await fetch("/api/orders", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items: cart().map(({ id, quantity }) => ({ id, quantity })), city: $("city").value }),
  })
  const answer = await response.json()
  $("result").textContent = response.ok
    ? `Pesanan ${answer.number} diterima. Ongkir ${answer.shipping ? money(answer.shipping) : "gratis"}, total ${money(answer.total)}.`
    : answer.detail
})
