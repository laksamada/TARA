/** Code that people paste into their own site. check_widget.py runs the same text. */

/** Starts Tara after the page has loaded. An async tag delays the load event for as long as its server stays silent. */
export const afterLoad = (attributes: (readonly [string, string])[]) => `<script>
addEventListener("load", () => {
  const tag = document.createElement("script")
${attributes.filter(([name]) => name !== "async" && name !== "defer")
    .map(([name, value]) => `  tag.setAttribute(${JSON.stringify(name)}, ${JSON.stringify(value)})`).join("\n")}
  document.body.append(tag)
})
</script>`

/** Keeps failures until the loader takes them over. widget/src/record.ts reads this list. */
export const EARLY = `<script>
(() => {
  const early = window.taraEarly = [], original = window.fetch
  const keep = (...found) => { if (early.length < 30) early.push([new Date().toISOString(), ...found]) }
  addEventListener("error", event => keep(event))
  addEventListener("unhandledrejection", event => keep(event))
  window.fetch = function taraFetch(...call) {
    return original.apply(this, call).then(
      answer => { if (answer.status >= 400) keep(call, answer); return answer },
      reason => { keep(call, null, reason); throw reason })
  }
})()
</script>`

export const IDENTIFY = `function connectTara() {
  Tara.identify(async () => {
    const answer = await fetch("/api/tara-token") // Ganti dengan endpoint tokenmu.
    if (answer.status === 401) return null // Tidak ada yang masuk.
    if (!answer.ok) throw new Error("Token belum bisa dibuat")
    return await answer.text()
  })
}
if (window.Tara?.identify) connectTara()
else addEventListener("tara:ready", connectTara, { once: true })`
