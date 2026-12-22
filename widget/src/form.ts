import "./form.css";
import { app, boot, busy, call, h, Problem, receipts, stored, tell, when, words, type Kept, type Listed } from "./shared";
import { leave, showReceipt } from "./receipt";
import type { PageSignals, Signals, Ticket } from "./types";

type Draft = { message: string; contact: string; name: string; sub?: string; attempt?: { nonce: string; input: string }; held?: Draft };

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
  const empty = { message: "", contact: "", name: "" };
  const stale = draft.get();
  // What a signed-in person left unsent, out of sight until the page says who is here now.
  let held = stale.sub ? stale : stale.held;
  const saved: Draft = stale.sub ? empty : stale;
  let attempt = saved.attempt;
  let signals: Signals | null = boot.mode === "hosted" ? {
    page: "", title: null, browser: browserName(), viewport: `${innerWidth}x${innerHeight}`,
    locale: navigator.language.slice(0, 35), release: null, errors: [], requests: [],
  } : null;
  let test = false, greeted = false;
  // The signed-in account, and the account that the words in the form belong to. After a page load
  // the page may be unable to say who is here, so a stored draft does not sign anyone in.
  let sub: string | undefined, writer: string | undefined;
  // The server does not accept the tokens of this site, so the report has no account.
  let refused = false;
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
    const own = message.value ? { message: message.value, contact: contact.value, name: name.value, sub: writer, attempt } : null;
    const aside = held?.message ? held : undefined;
    return draft.set(own || aside ? { ...own ?? empty, held: aside } : null);
  }

  function fill(from: Draft) {
    [message.value, contact.value, name.value, attempt] = [from.message, from.contact, from.name, from.attempt];
    measure();
  }

  /** The panel was opened again, and the page has not said yet whether the same person is here. */
  function hold() {
    if (!writer) return;
    if (message.value || contact.value) held = { message: message.value, contact: contact.value, name: name.value, sub: writer, attempt };
    fill(empty);
    writer = undefined;
    // Without the receipt on screen, a new report can already be written.
    (form.isConnected ? recent : app).classList.add("asking");
  }

  function restore() {
    if (!held || message.value || contact.value || name.value) return;
    fill(held);
    writer = held.sub;
    held = undefined;
  }

  function reveal() {
    recent.classList.remove("asking");
    if (!app.classList.contains("asking")) return;
    app.classList.remove("asking");
    // What is hidden loses the cursor.
    if (document.hasFocus() && document.activeElement === document.body) (form.isConnected ? message : app.querySelector("h1"))?.focus({ preventScroll: true });
  }

  function measure() {
    const size = message.value.length;
    count.hidden = size < 1700;
    count.textContent = `${size.toLocaleString("id-ID")} dari 2.000 karakter`;
  }

  let listed = "";
  function attached() {
    const untimed = <T extends { at: string }>(items: T[]) => items.map(({ at: _, ...item }) => item);
    const key = JSON.stringify([!!sub && !refused, technical.checked && signals
      && { ...signals, errors: untimed(signals.errors), requests: untimed(signals.requests) }]);
    if (key === listed) return;
    listed = key;
    // Someone may be reading a stack while the page behind keeps failing.
    const code = (stack: Element) => stack.querySelector("pre")!.textContent;
    const open = new Set([...list.querySelectorAll("details[open]")].map(code));
    const active = document.hasFocus() && list.contains(document.activeElement) ? document.activeElement! : null;
    const reading = active && code(active.closest("details")!);
    const rows: [string, Node | string][] = [];
    if (sub && !refused) rows.push(["Akun", `Akunmu di ${boot.site}`]);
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
    for (const stack of list.querySelectorAll("details")) {
      stack.open = open.has(code(stack));
      if (active && code(stack) === reading) stack.querySelector<HTMLElement>(active.tagName)!.focus({ preventScroll: true });
    }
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
    account = [];
    recent.hidden = true;
    error.textContent = "";
    // Attaching the form again would take the cursor out of it.
    if (!form.isConnected) app.replaceChildren(...view);
  }

  function showName() {
    nameField.hidden = !!sub && !refused;
    attached();
  }

  function know(token: string | null) {
    const before = sub;
    try {
      // Only used to choose which saved receipts to show. The server checks the signature.
      const part = token!.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      sub = JSON.parse(atob(part)).sub || undefined;
    } catch { sub = undefined; }
    if (sub !== before) refused = false;
    if (writer && writer !== sub) fill(empty);
    if ((writer ?? before) && (writer ?? before) !== sub) reset();
    writer = sub;
    // Nobody signed in may also mean that the page is not ready to say so. The words wait for their owner.
    if (sub && held?.sub === sub) restore();
    else if (sub) held = undefined;
    keep();
    showName();
  }

  async function submit() {
    error.textContent = "";
    message.removeAttribute("aria-invalid");
    const text = message.value.trim();
    if (text.length < 3) return fail("Ceritakan dulu apa yang terjadi, minimal 3 huruf.", message);
    if (text.length > 2000) return fail("Tulisanmu lebih dari 2.000 karakter. Persingkat sedikit, lalu kirim lagi.", message);
    const body = { message: message.value, contact: contact.value.trim() || null, name: sub && !refused ? null : name.value.trim() || null, test };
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
      const kept = receipts.add({ receipt, id: ticket.id, key: boot.key, at: ticket.created_at, ...(owner ? { sub: owner } : {}) });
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
      showReceipt(receipt, ticket, { fresh: true, kept, back: ["Tulis laporan lain", home] });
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

  async function mine(given?: string | null) {
    const token = given === undefined ? await identity() : given;
    const reader = sub;
    let found: Listed[] = [];
    if (token) try {
      found = await call<Listed[]>(`/intake/${encodeURIComponent(boot.key)}/mine`, { token: boot.token, identity: token });
      if (reader === sub) refused = false;
    } catch (problem) {
      // The reports kept in this browser are still listed.
      if (reader === sub && problem instanceof Problem && problem.code === "identity") refused = true;
    }
    if (reader !== sub) return;
    showName();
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
      if (data.asking) hold();
      if (!greeted) { greeted = true; void sayHello(data.check); void mine(); }
    } else if (data.type === "identity") {
      const token = boot.identity === false ? null : data.token;
      // false: the page could not say who this is, so nobody signed in or out.
      if (token === false) { restore(); writer ??= sub; }
      else know(token);
      reveal();
      if (answerIdentity) answerIdentity(token || null);
      // The page signed someone in or out while the form was loaded.
      else if (token !== false) void mine(token);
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
