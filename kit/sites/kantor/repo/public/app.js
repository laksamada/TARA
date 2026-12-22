const $ = id => document.getElementById(id)
const load = async () => (await fetch("/api/cuti")).json()
const list = saved => $("saved").replaceChildren(...(saved.length ? saved.map(item => `Nomor ${item.number}, ${item.name}, ${item.day}`) : ["Belum ada pengajuan."])
  .map(text => Object.assign(document.createElement("li"), { textContent: text })))

const { people, saved } = await load()
$("name").append(...people.map(name => new Option(name)))
$("day").value = new Date(Date.now() + 7 * 86_400_000).toISOString().slice(0, 10)
list(saved)

$("form").addEventListener("submit", async event => {
  event.preventDefault()
  $("result").textContent = "Mengirim pengajuan..."
  const response = await fetch("/api/cuti", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: $("name").value, day: $("day").value, reason: $("reason").value }),
  })
  const answer = await response.json()
  if (!response.ok) { $("result").textContent = answer.detail; return }
  list((await load()).saved)
  const receipt = await fetch(`/api/cuti/${answer.number}/bukti`)
  $("result").textContent = receipt.ok ? (await receipt.json()).text : "Bukti pengajuan tidak bisa ditampilkan."
})
