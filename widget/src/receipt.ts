import { action, app, boot, busy, call, h, Problem, when, words } from "./shared";
import type { Question, Ticket } from "./types";

const MASKED: Record<string, string> = {
  email: "alamat email", tautan: "tautan", nomor: "nomor", rahasia: "kata sandi atau kode rahasia",
};
let watching = 0;

/** Stop polling when another view takes over. */
export const leave = () => { watching++; };

function region(className = "") {
  const node = h("div", { className });
  let last = "";
  return {
    node,
    /** Rebuild only when the data changed, so focus and half-written text survive a refresh. */
    show(key: unknown, build: () => (Node | null)[]) {
      const next = JSON.stringify(key);
      if (next === last) return false;
      last = next;
      node.replaceChildren(...build().filter((part): part is Node => part !== null));
      node.hidden = !node.childNodes.length;
      return true;
    },
  };
}

export function showReceipt(receipt: string, first: Ticket, options: { fresh?: boolean; kept?: boolean; back?: [string, () => void] } = {}) {
  const mine = ++watching;
  let ticket = first;
  const link = `${location.origin}/t/#${receipt}`;
  const status = region("status"), question = region("ask"), confirm = region("ask"), thread = region("thread");
  status.node.setAttribute("role", "status");
  const alert = h("p", { className: "error" });
  alert.setAttribute("role", "alert");
  // The conversation itself is not announced, because it would be read out as a whole.
  const news = h("p", { className: "unseen" });
  news.setAttribute("role", "status");
  const announce = (text: string) => news.replaceChildren(h("span", null, text));
  const replied = (state: Ticket) => state.replies.filter(reply => reply.from === "team").length;
  const stale = h("p", { className: "hint", hidden: true }, "Status belum bisa diperbarui. Kami coba lagi sebentar lagi.");

  async function act(path: string, body: object) {
    alert.textContent = "";
    try {
      update(await call<Ticket>("/intake/receipts/" + path, { receipt, ...body }));
      return true;
    } catch (error) {
      alert.textContent = words(error);
      if (error instanceof Problem && error.code === "state") await refresh();
      return false;
    }
  }

  function ask(item: Question) {
    const send = (answer: string) => async () => { if (await act("answer", { answer })) title.focus(); };
    const skip = action("Lewati", send(""), "quiet");
    const heading = h("h2", { id: "ask" }, item.text);
    if (item.options.length) {
      const choices = h("div", { className: "choices" }, ...item.options.map(o => action(o.label, send(o.value), "choice")), skip);
      choices.setAttribute("role", "group");
      choices.setAttribute("aria-labelledby", "ask");
      return [heading, choices];
    }
    const input = h("input", { type: "text", maxLength: 120, id: "where", autocomplete: "off" });
    input.setAttribute("aria-labelledby", "ask");
    const button = h("button", { type: "submit", className: "main" }, "Kirim jawaban");
    const form = h("form", { noValidate: true }, input, h("p", { className: "hint" }, "Misalnya nama halaman, menu, atau tombolnya."),
      h("div", { className: "row" }, button, skip));
    form.addEventListener("submit", event => {
      event.preventDefault();
      if (input.value.trim()) void busy(button, send(input.value));
      else input.focus();
    });
    return [heading, form];
  }

  function works(state: Ticket) {
    const detail = h("textarea", { id: "detail", rows: 3 });
    const more = h("div", { hidden: true },
      h("label", { htmlFor: "detail" }, "Apa yang masih salah? (boleh kosong)"), detail,
      action("Kirim", async () => { if (await act("confirm", { works: false, detail: detail.value || null })) title.focus(); }));
    const no = h("button", { type: "button", className: "choice" }, "Masih bermasalah");
    no.setAttribute("aria-expanded", "false");
    no.addEventListener("click", () => {
      more.hidden = !more.hidden;
      no.setAttribute("aria-expanded", String(!more.hidden));
      if (!more.hidden) detail.focus();
    });
    if (state.status === "verified") return [h("div", { className: "choices" }, no), more];
    const yes = action("Ya, sudah", async () => { if (await act("confirm", { works: true })) title.focus(); }, "choice");
    return [h("h2", null, "Sudah bisa?"), h("div", { className: "choices" }, yes, no), more];
  }

  function update(next: Ticket) {
    const more = replied(next) > replied(ticket);
    ticket = next;
    stale.hidden = true;
    const told = status.show([next.label, next.answer], () => [
      h("p", { className: "label" }, next.test ? "Laporan uji" : next.label),
      h("p", { className: "answer" }, next.test ? "Laporan uji sudah masuk. Lihat hasilnya di Tara." : next.answer)]);
    question.show(next.question, () => (next.question ? ask(next.question) : []));
    confirm.show([next.can_confirm, next.status === "verified"],
      () => (next.can_confirm || (next.status === "verified" && !next.test) ? works(next) : []));
    thread.show(next.replies, () => (next.replies.length ? [h("h2", null, "Percakapan"), h("ol", null, ...next.replies.map(reply =>
      h("li", { className: reply.from }, h("p", { className: "from" }, reply.from === "you" ? "Kamu" : "Petugas", ", ",
        h("time", { dateTime: reply.at }, when(reply.at))), h("p", { className: "words" }, reply.body))))] : []));
    if (more && !told) announce("Ada balasan baru dari petugas.");
  }

  async function refresh() {
    try {
      const next = await call<Ticket>("/intake/receipts/read", { receipt });
      if (mine === watching) update(next);
    } catch { if (mine === watching) stale.hidden = false; }
  }

  async function watch() {
    const began = Date.now();
    for (;;) {
      const age = Date.now() - began;
      await new Promise(done => setTimeout(done, age < 30_000 ? 3000 : age < 600_000 ? 15_000 : 60_000));
      if (mine !== watching || age > 7_200_000) return;
      // A closed panel has no width. There is nobody to show an update to.
      if (!document.hidden && innerWidth > 0) await refresh();
    }
  }

  const copied = h("p", { className: "hint" });
  copied.setAttribute("role", "status");
  const copy = h("button", { type: "button", className: "quiet" }, "Salin tautan laporan");
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(link);
      copied.textContent = "Tautan disalin. Siapa pun yang memegang tautan ini bisa membuka laporanmu.";
    } catch {
      const field = h("input", { type: "text", readOnly: true, value: link });
      field.setAttribute("aria-label", "Tautan laporan");
      copied.replaceChildren("Salin tautan ini. Siapa pun yang memegangnya bisa membuka laporanmu.", field);
      field.select();
    }
  });

  const body = h("textarea", { id: "reply", rows: 2 });
  const send = h("button", { type: "submit", className: "second" }, "Kirim keterangan");
  const reply = h("form", { noValidate: true, className: "reply", hidden: first.test },
    h("label", { htmlFor: "reply" }, "Ada yang mau ditambahkan?"), body, send);
  reply.addEventListener("submit", event => {
    event.preventDefault();
    if (!body.value.trim()) return body.focus();
    void busy(send, async () => { if (await act("reply", { body: body.value })) { body.value = ""; announce("Keteranganmu terkirim."); } });
  });

  const title = h("h1", { tabIndex: -1 }, options.fresh ? "Laporanmu sudah masuk" : "Laporanmu");
  const masked = first.masked.map(kind => MASKED[kind]).filter(Boolean);
  const again = options.back && h("button", { type: "button", className: "quiet" }, options.back[0]);
  again?.addEventListener("click", options.back![1]);
  app.replaceChildren(
    title,
    h("p", { className: "number" }, "Nomor laporan ", h("strong", null, first.id), `. Untuk ${first.site}, dikirim ${when(first.created_at)}`),
    options.fresh ? h("p", null, "Kamu boleh menutup halaman ini." + (first.test ? ""
      : options.kept ? " Untuk melihat jawabannya, buka lagi formulir ini di peramban yang sama atau simpan tautan laporan."
      : " Untuk melihat jawabannya, simpan tautan laporan ini.")) : "",
    status.node, stale, alert, question.node, confirm.node, thread.node, reply,
    h("section", { className: "yours" }, h("h2", null, "Yang kamu tulis"), h("p", { className: "words" }, first.message),
      masked.length > 0 && h("p", { className: "hint" },
        `Kami menyamarkan ${new Intl.ListFormat("id").format(masked)} sebelum menyimpannya.`)),
    h("div", { className: "row foot" }, copy, again ?? ""), copied, news);
  if (boot.mode === "receipt") document.title = "Laporanmu di " + first.site;
  update(ticket);
  title.focus();
  void watch();
}
