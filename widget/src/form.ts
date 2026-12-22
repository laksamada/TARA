import "./form.css";
import { app, boot, busy, call, h, Problem, receipts, stored, tell, when, words, type Kept, type Listed } from "./shared";
import { leave, showReceipt } from "./receipt";
import type { PageSignals, Signals, Ticket } from "./types";

type Draft = { message: string; contact: string; name: string; sub?: string; attempt?: { nonce: string; input: string } };

function browserName() {
  const agent = navigator.userAgent;
  const version = (pattern: RegExp) => pattern.exec(agent)?.[1];
  const found = ([["Edge", /Edg\w*\/(\d+)/], ["Opera", /OPR\/(\d+)/], ["Samsung Internet", /SamsungBrowser\/(\d+)/],
    ["Firefox", /(?:Firefox|FxiOS)\/(\d+)/], ["Chrome", /(?:Chrome|CriOS)\/(\d+)/], ["Safari", /Version\/(\d+).*Safari/],
  ] as [string, RegExp][]).find(([, pattern]) => version(pattern));
  const system = /Android/.test(agent) ? "Android" : /iPhone|iPad/.test(agent) ? "iOS" : /Windows/.test(agent) ? "Windows"
    : /Mac OS X/.test(agent) ? "macOS" : /CrOS/.test(agent) ? "ChromeOS" : /Linux/.test(agent) ? "Linux" : "";
  return ((found ? `${found[0]} ${version(found[1])}` : "Peramban lain") + (system && ` di ${system}`)).slice(0, 80);
}

/** One request holds at most 32 KB. Older stacks go first, and before the list is shown. */
function fit(found: Signals) {
  // A text cut in the middle of an emoji leaves half a character, and the server refuses the whole report.
  const signals = JSON.parse(JSON.stringify(found), (_, value) =>
    typeof value === "string" ? value.replace(/\p{Surrogate}/gu, "") : value) as Signals;
  for (const error of signals.errors) {
    if (new TextEncoder().encode(JSON.stringify(signals)).length < 20_000) break;
    error.stack = null;
  }
  return signals;
}

function startForm() {
  const draft = stored<Draft>("sessionStorage", "tara:draft:" + boot.key, { message: "", contact: "", name: "" });
  const saved = draft.get();
  let attempt = saved.attempt;
  let signals: Signals | null = boot.mode === "hosted" ? {
    page: "", title: null, browser: browserName(), viewport: `${innerWidth}x${innerHeight}`,
    locale: navigator.language.slice(0, 35), release: null, errors: [], requests: [],
  } : null;
  let test = false, greeted = false;
  // The signed-in account, and the account that the words in the form belong to. After a page load
  // the page may be unable to say who is here, so a stored draft does not sign anyone in.
  let sub: string | undefined, writer = saved.sub;
  let account: Listed[] = [];
  let asked: Promise<string | null> | null = null;
  let answerIdentity: ((token: string | null) => void) | null = null;

  const message = h("textarea", { id: "message", rows: 5, value: saved.message });
  message.setAttribute("aria-describedby", "help count error");
  const count = h("p", { id: "count", className: "hint", hidden: true });
  const contact = h("input", { type: "text", id: "contact", maxLength: 120, value: saved.contact, autocomplete: "email" });
  contact.setAttribute("aria-describedby", "contact-help");
  const name = h("input", { type: "text", id: "name", maxLength: 80, value: saved.name, autocomplete: "name" });
  const nameField = h("div", null, h("label", { htmlFor: "name" }, "Nama (boleh kosong)"), name);
  const error = h("p", { id: "error", className: "error" });
  error.setAttribute("role", "alert");
  const technical = h("input", { type: "checkbox", id: "technical", checked: true });
  const list = h("div");
  const notice = h("p", { className: "notice", hidden: true });
  const send = h("button", { type: "submit", className: "main" }, "Kirim laporan");
  const recent = h("section", { className: "recent", hidden: true });
  const more = h("details", null, h("summary", null, "Yang ikut dikirim"),
    h("p", { className: "hint" }, "Tulisanmu, serta nama dan kontak kalau kamu isi. Isi halaman, isi formulir, dan kata sandi di situs ini tidak ikut."),
    h("div", { className: "check" }, technical, h("label", { htmlFor: "technical" }, "Sertakan rincian teknis")), list);
  const form = h("form", { noValidate: true },
    notice,
    boot.mode === "hosted" && h("p", { className: "site" }, "Laporan untuk ", h("strong", null, boot.site)),
    h("h1", null, h("label", { htmlFor: "message" }, "Apa yang terjadi?")),
    h("p", { id: "help", className: "hint" }, "Tulis dengan kata-katamu sendiri, misalnya “tombol bayar tidak bisa ditekan”."),
    message, count,
    h("div", { className: "pair" }, nameField,
      h("div", null, h("label", { htmlFor: "contact" }, "Kontak (boleh kosong)"), contact)),
    h("p", { id: "contact-help", className: "hint" }, "Isi email atau nomor WhatsApp kalau kamu mau dihubungi."),
    more, error, send);
  const view = [form, recent];

  function keep() {
    // Without a message nothing is lost, and the next person does not find a contact of someone else.
    return draft.set(message.value ? { message: message.value, contact: contact.value, name: name.value, sub: writer, attempt } : null);
  }

  function measure() {
    const size = message.value.length;
    count.hidden = size < 1700;
    count.textContent = `${size.toLocaleString("id-ID")} dari 2.000 karakter`;
  }

  function attached() {
    const rows: [string, Node | string][] = [];
    if (sub) rows.push(["Akun", `Akunmu di ${boot.site}`]);
    if (technical.checked && signals) {
      const add = (label: string, value: string | null) => { if (value) rows.push([label, value]); };
      add("Halaman", signals.page);
      add("Judul", signals.title);
      add("Peramban", signals.browser);
      add("Ukuran", signals.viewport.replace("x", " × ") + " piksel");
      add("Bahasa", signals.locale);
      add("Versi", signals.release);
      if (signals.errors.length) rows.push(["Pesan error", h("ul", null, ...signals.errors.map(item => h("li", null,
        h("code", null, item.message), item.stack && h("details", null, h("summary", null, "Lokasi di kode"), h("pre", { tabIndex: 0 }, item.stack)))))]);
      if (signals.requests.length) rows.push(["Permintaan gagal", h("ul", null, ...signals.requests.map(item => h("li", null,
        h("code", null, `${item.method} ${item.path}`), item.status ? `, status ${item.status}` : ", tidak ada jawaban")))]);
    }
    list.replaceChildren(rows.length ? h("dl", null, ...rows.flatMap(([label, value]) => [h("dt", null, label), h("dd", null, value)])) : "");
  }

  function fail(text: string, field?: HTMLElement) {
    error.textContent = text;
    if (field === message) message.setAttribute("aria-invalid", "true");
    field?.focus();
  }

  function identity() {
    if (boot.mode !== "frame") return Promise.resolve(null);
    return asked ??= new Promise<string | null>(done => {
      answerIdentity = token => { clearTimeout(timer); asked = answerIdentity = null; done(token); };
      const timer = setTimeout(answerIdentity, 5000, null);
      tell("need-identity");
    });
  }

  /** The next person must not read or continue what the previous one wrote. */
  function reset() {
    leave();
    for (const field of [message, contact, name]) field.value = "";
    attempt = undefined;
    account = [];
    recent.hidden = true;
    error.textContent = "";
    measure();
    app.replaceChildren(...view);
  }

  function know(token: string | null) {
    try {
      // Only used to choose which saved receipts to show. The server checks the signature.
      const part = token!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      sub = JSON.parse(atob(part)).sub || undefined;
    } catch { sub = undefined; }
    nameField.hidden = !!sub;
    if (writer && writer !== sub) reset();
    writer = sub;
    keep();
    attached();
  }

  async function submit() {
    error.textContent = "";
    message.removeAttribute("aria-invalid");
    const text = message.value.trim();
    if (text.length < 3) return fail("Ceritakan dulu apa yang terjadi, minimal 3 huruf.", message);
    if (text.length > 2000) return fail("Tulisanmu lebih dari 2.000 karakter. Persingkat sedikit, lalu kirim lagi.", message);
    const body = { message: message.value, contact: contact.value.trim() || null, name: sub ? null : name.value.trim() || null, test };
    const input = JSON.stringify(body);
    // The same words after a lost answer are the same report. Changed words are a new one.
    if (attempt?.input !== input) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      attempt = { nonce: Array.from(bytes, b => b.toString(16).padStart(2, "0")).join(""), input };
    }
    const safe = keep();
    let owner = writer;
    try {
      const token = await identity();
      // Someone else signed in while this was being sent. The form is empty again.
      if (owner && owner !== writer) return void mine();
      owner = writer;
      const { receipt, ticket } = await call<{ receipt: string; ticket: Ticket }>(`/intake/${encodeURIComponent(boot.key)}/reports`,
        { token: boot.token, nonce: attempt!.nonce, ...body, identity: token, signals: technical.checked ? signals : null });
      receipts.add({ receipt, id: ticket.id, key: boot.key, at: ticket.created_at, ...(owner ? { sub: owner } : {}) });
      tell("sent", { id: ticket.id });
      if (signals) signals = { ...signals, errors: [], requests: [] };
      more.open = false;
      attached();
      setTest(false);
      // The account changed after the report left. The form already belongs to the next person.
      if (owner && owner !== writer) return;
      attempt = undefined;
      message.value = "";
      measure();
      keep();
      showReceipt(receipt, ticket, { fresh: true, back: ["Tulis laporan lain", home] });
    } catch (problem) {
      if (owner && owner !== writer) return;
      if (problem instanceof Problem && problem.code === "nonce") attempt = undefined;
      if (problem instanceof Problem && problem.code === "frame") {
        const kept = safe ? "Tulisanmu tetap ada." : "Salin tulisanmu dulu supaya tidak hilang.";
        fail(boot.mode === "hosted" ? `Halaman ini sudah terlalu lama terbuka. Muat ulang, lalu kirim lagi. ${kept}`
          : `Formulir ini sudah terlalu lama terbuka. Tutup, buka lagi, lalu kirim. ${kept}`);
      } else fail(words(problem));
    }
  }

  function setTest(on: boolean, text = "") {
    test = on;
    notice.hidden = !text;
    notice.textContent = text;
    send.textContent = on ? "Kirim laporan uji" : "Kirim laporan";
    if (on && !message.value) message.value = "Uji pemasangan Tara.";
  }

  async function sayHello(check?: string) {
    try {
      const seen = await call<{ check: boolean }>(`/intake/${encodeURIComponent(boot.key)}/seen`, { token: boot.token, check: check ?? null });
      if (!check) return;
      if (seen.check) setTest(true, "Mode uji. Kirim laporan ini untuk memastikan Tara terpasang dengan benar. Petugas tidak perlu menanganinya.");
      else setTest(false, "Kode uji ini sudah tidak berlaku. Buat yang baru dari halaman situs di Tara.");
    } catch { /* Reporting still works when this record is lost. */ }
  }

  async function showRecent() {
    const reader = sub;
    const local = receipts.all().filter(item => item.key === boot.key && (!item.sub || item.sub === sub)).slice(0, 5);
    const known = new Set(account.map(item => item.id));
    const loaded = await Promise.all(local.filter(item => !known.has(item.id)).map(async (item: Kept) => {
      try {
        return { ...await call<Ticket>("/intake/receipts/read", { receipt: item.receipt }), receipt: item.receipt } as Listed;
      } catch (problem) {
        if (problem instanceof Problem && problem.status === 404) receipts.drop(old => old.id === item.id);
        return null;
      }
    }));
    if (reader !== sub) return;
    const items = [...account, ...loaded.filter((item): item is Listed => item !== null)]
      .sort((a, b) => (a.created_at < b.created_at ? 1 : -1)).slice(0, 5);
    recent.hidden = !items.length;
    const forget = h("button", { type: "button", className: "quiet" }, "Hapus daftar dari peramban ini");
    forget.addEventListener("click", () => { receipts.drop(item => item.key === boot.key); void showRecent(); message.focus(); });
    recent.replaceChildren(h("h2", null, "Laporanmu sebelumnya"), h("ul", null, ...items.map(item => {
      const inside = [h("span", { className: "words" }, item.message), h("span", { className: "hint" }, `${item.label}, ${when(item.created_at)}`)];
      const open = h("button", { type: "button", disabled: !item.receipt }, ...inside);
      open.addEventListener("click", () => showReceipt(item.receipt!, item, { back: ["Kembali ke formulir", home] }));
      return h("li", null, open);
    })), local.length ? forget : "");
  }

  function home() {
    leave();
    app.replaceChildren(...view);
    message.focus();
    void showRecent();
  }

  async function mine() {
    const token = await identity();
    const reader = sub;
    let found: Listed[] = [];
    if (token) try {
      found = await call<Listed[]>(`/intake/${encodeURIComponent(boot.key)}/mine`, { token: boot.token, identity: token });
    } catch { /* The reports kept in this browser are still listed. */ }
    if (reader !== sub) return;
    account = found;
    if (form.isConnected) await showRecent();
  }

  form.addEventListener("submit", event => { event.preventDefault(); void busy(send, submit).then(() => setLabel()); });
  // busy() restores the old label, which may be out of date after a test report.
  const setLabel = () => { send.textContent = test ? "Kirim laporan uji" : "Kirim laporan"; };
  form.addEventListener("input", () => { keep(); measure(); });
  technical.addEventListener("change", attached);
  message.addEventListener("keydown", event => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) { event.preventDefault(); form.requestSubmit(); }
  });

  addEventListener("message", event => {
    if (boot.mode !== "frame" || event.source !== parent || event.origin !== boot.origin) return;
    const data = event.data;
    if (data?.source !== "tara" || data.v !== 1) return;
    if (data.type === "init") {
      const page = data.signals as PageSignals;
      signals = fit({ ...page, browser: browserName(), ...(boot.capture ? {} : { errors: [], requests: [] }) });
      attached();
      if (!greeted) { greeted = true; void sayHello(data.check); void mine(); }
    } else if (data.type === "identity") {
      // false: the page could not say who this is, so nobody signed in or out.
      if (data.token !== false) know(data.token);
      if (answerIdentity) answerIdentity(data.token || null);
      // The page signed someone in or out while the form was loaded.
      else if (data.token !== false) void mine();
    }
  });
  // The page behind sends news while the panel is open. Only opening the panel moves the cursor.
  // A click from the page also lands here, before the button is released. Scrolling would lose that click.
  addEventListener("focus", () => {
    if (boot.mode === "frame" && form.isConnected && document.activeElement === document.body) message.focus({ preventScroll: true });
  });

  attached();
  measure();
  app.replaceChildren(...view);
  if (boot.mode === "hosted") { message.focus(); void showRecent(); }
}

async function startReceipt() {
  leave();
  const receipt = location.hash.slice(1);
  const say = (title: string, text: string, retry = false) => {
    const again = h("button", { type: "button", className: "main" }, "Coba lagi");
    again.addEventListener("click", () => void startReceipt());
    app.replaceChildren(h("h1", null, title), h("p", null, text), retry ? again : "");
  };
  if (!receipt) return say("Buka tautan laporanmu", "Pakai tautan yang kamu salin setelah mengirim laporan. Isinya diawali /t/# lalu sederet huruf dan angka.");
  try {
    showReceipt(receipt, await call<Ticket>("/intake/receipts/read", { receipt }));
  } catch (problem) {
    if (problem instanceof Problem && problem.status === 404) say("Laporan tidak ditemukan", "Periksa lagi tautannya. Mungkin ada bagian yang tidak ikut tersalin.");
    else say("Laporan belum bisa dibuka", "Periksa koneksimu, lalu coba lagi.", true);
  }
}

if (parent !== window) {
  addEventListener("keydown", event => { if (event.key === "Escape" && !event.isComposing) tell("close"); });
  const size = () => tell("resize", { height: document.documentElement.offsetHeight });
  new ResizeObserver(size).observe(document.body);
}
if (boot.mode === "receipt") {
  void startReceipt();
  addEventListener("hashchange", () => void startReceipt());
} else if (boot.mode !== "closed") startForm();
tell("ready");
