import css from "./loader.css";
import { cleanPath } from "./clean";
import { record } from "./record";
import type { PageSignals } from "./types";

type Token = string | null | undefined;
const MARK = Symbol.for("tara.widget");
const STALE = 90 * 60_000;

function start() {
  const page = window as unknown as Record<string | symbol, unknown>;
  if (page[MARK]) return;
  const current = document.currentScript;
  const script = current instanceof HTMLScriptElement ? current
    : document.querySelector<HTMLScriptElement>('script[data-site][src*="/widget/"]');
  const site = script?.dataset.site?.trim();
  if (!script?.src || !site) return console.warn("Tara: tambahkan data-site pada tag script.");
  page[MARK] = true;

  const origin = new URL(script.src).origin;
  const label = script.dataset.label?.trim().slice(0, 40) || "Laporkan masalah";
  const recorder = script.dataset.capture === "off" ? null : record(origin, noticed);
  const host = document.createElement("tara-widget");
  const shadow = host.attachShadow({ mode: "open" });
  let release: string | null = null;
  let getToken: (() => Token | Promise<Token>) | null = null;
  let check = checkCode();
  let frame: HTMLIFrameElement | null = null;
  let ready = false, born = 0, timer = 0, soon = 0, asked = "";
  let back: HTMLElement | null = null;

  // Built with DOM calls because some pages forbid HTML strings through Trusted Types.
  function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {}, ...kids: Node[]) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids);
    return node;
  }
  const text = (value: string) => document.createTextNode(value);
  const svg = (tag: string, attributes: Record<string, string>) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const name in attributes) node.setAttribute(name, attributes[name]);
    return node;
  };
  const icon = svg("svg", { viewBox: "0 0 32 32", "aria-hidden": "true" });
  icon.append(svg("path", { transform: "rotate(-12 16 16)", d: "M4 6h24a2 2 0 0 1 2 2v5a3 3 0 0 0 0 6v5a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-5a3 3 0 0 0 0-6V8a2 2 0 0 1 2-2Zm0 2v3.5a5 5 0 0 1 0 9V24h7V8Z" }));

  const button = el("button", { type: "button", className: "open", onclick: open }, icon, el("span", {}, text(label)));
  button.setAttribute("aria-haspopup", "dialog");
  const message = el("p");
  message.setAttribute("role", "status");
  const actions = el("div", { hidden: true },
    el("button", { type: "button", onclick: load }, text("Coba lagi")),
    el("a", { href: `${origin}/r/${encodeURIComponent(site)}`, target: "_blank", rel: "noopener" }, text("Buka di halaman baru")));
  const note = el("div", { className: "note" }, message, actions);
  const dialog = el("dialog", {},
    el("header", {}, el("h2", { id: "title" }, text(label)), el("button", { type: "button", onclick: close }, text("Tutup"))), note);
  dialog.setAttribute("aria-labelledby", "title");
  // Keys pressed in this panel must not trigger shortcuts, or close dialogs, on the page behind it.
  dialog.addEventListener("keydown", event => {
    event.stopPropagation();
    if (event.key === "Escape" && !event.defaultPrevented) { event.preventDefault(); escape(); }
  });
  dialog.addEventListener("close", () => {
    // This event arrives late. The panel may be open again by now.
    if (dialog.open) return;
    button.hidden = false;
    (back?.isConnected && back !== document.body && back !== host ? back : button).focus();
  });
  const root = el("div", { className: script.dataset.position === "kiri" ? "left" : "" }, button, dialog);
  try {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(css);
    shadow.adoptedStyleSheets = [sheet];
  } catch {
    shadow.append(el("style", {}, text(css)));
  }
  shadow.append(root);

  function signals(): PageSignals {
    return {
      page: cleanPath(location.pathname), title: document.title.slice(0, 200) || null,
      viewport: `${innerWidth}x${innerHeight}`, locale: (navigator.language || "").slice(0, 35), release,
      errors: recorder?.errors() ?? [], requests: recorder?.requests() ?? [],
    };
  }

  function send(type: string, data: object = {}) {
    if (ready) frame?.contentWindow?.postMessage({ source: "tara", v: 1, type, ...data }, origin);
  }

  /** `asking` announces that the page is being asked who is here now. */
  const greet = (asking = false) => send("init", { signals: signals(), check, asking, page_origin: location.origin });

  /** What fails while the panel is open belongs in this report too. */
  function noticed() {
    if (dialog.open && !soon) soon = window.setTimeout(() => { soon = 0; greet(); }, 500);
  }

  async function identity() {
    const source = getToken;
    // null means nobody is signed in. false means the page could not say, so the form keeps what it has.
    let token: Token | false = false;
    try {
      token = source && await Promise.race([source(), new Promise<false>(done => setTimeout(done, 4000, false))]);
    } catch { /* The report is still worth sending without an identity. */ }
    // A slow answer about the previous person must not arrive after a sign-out.
    if (source !== getToken) return;
    // A report leaves as soon as the form has this answer, so the page and its failures are read now.
    asked = new Date().toISOString();
    greet();
    send("identity", { token: typeof token === "string" || token === false ? token : null });
  }

  function load() {
    frame?.remove();
    clearTimeout(timer);
    ready = false;
    born = Date.now();
    note.hidden = false;
    actions.hidden = true;
    message.textContent = "Membuka formulir…";
    frame = el("iframe", { title: label, className: "waiting", referrerPolicy: "origin", allow: "clipboard-write" });
    frame.src = `${origin}/frame/${encodeURIComponent(site!)}`;
    dialog.append(frame);
    timer = window.setTimeout(() => {
      message.textContent = "Formulir belum bisa dibuka di sini. Coba lagi, atau buka di halaman baru.";
      actions.hidden = false;
    }, 8000);
  }

  function mount() {
    if (!host.isConnected) document.documentElement.append(host);
  }
  // A framework that renders the whole document again removes what it does not know. A page that insists wins.
  let repairs = 0;
  const watch = new MutationObserver(() => {
    if (host.isConnected) return;
    mount();
    if (++repairs === 5) watch.disconnect();
  });

  /** Everything outside a modal dialog is inert, so the panel has to become one as well. */
  function behindModal() {
    try { return !!document.querySelector("dialog:modal"); } catch { /* This browser does not know :modal. */ }
    return false;
  }

  function open() {
    mount();
    if (dialog.open) return;
    back = document.activeElement as HTMLElement | null;
    if (matchMedia("(max-width: 600px)").matches || behindModal()) dialog.showModal();
    else dialog.show();
    button.hidden = true;
    // The form key lasts two hours. The frame keeps unsent text when it is opened again.
    if (!frame || !frame.isConnected || Date.now() - born > STALE) load();
    else if (ready) {
      // An app without page loads may have changed the account since the last time.
      greet(!!getToken);
      if (getToken) void identity();
      frame.focus();
    } else load();
  }

  function close() {
    if (dialog.open) dialog.close();
  }

  /** The page has the focus again before the key comes up, and must not act on that Escape. */
  function escape() {
    if (!dialog.open) return;
    close();
    const over = new AbortController();
    const swallow = (event: KeyboardEvent) => {
      const same = event.key === "Escape" && (event.type === "keyup" || event.repeat);
      if (same) { event.preventDefault(); event.stopImmediatePropagation(); }
      if (!same || event.type === "keyup") over.abort();
    };
    for (const name of ["keyup", "keydown"] as const) addEventListener(name, swallow, { capture: true, signal: over.signal });
  }

  function onMessage(event: MessageEvent) {
    if (!frame || event.source !== frame.contentWindow || event.origin !== origin) return;
    const data = event.data;
    if (data?.source !== "tara" || data.v !== 1) return;
    if (data.type === "ready") {
      ready = true;
      clearTimeout(timer);
      note.hidden = true;
      frame.className = "";
      greet();
      // A person who already went on typing in the page keeps the cursor.
      if (dialog.open && (shadow.activeElement || document.activeElement === document.body)) frame.focus();
    } else if (data.type === "need-identity") void identity();
    else if (data.type === "close") escape();
    else if (data.type === "resize" && data.height > 0) frame.style.height = Math.min(data.height, 4000) + "px";
    // These failures now belong to a report. The next one should only carry what happens later.
    else if (data.type === "sent") { recorder?.forget(asked); check = undefined; }
  }
  addEventListener("message", onMessage);

  const api = {
    open,
    identify(source: () => Token | Promise<Token>) {
      getToken = typeof source === "function" ? source : null;
      if (ready) void identity();
    },
    logout() { getToken = null; if (ready) void identity(); },
    setContext(context: { release?: string }) {
      release = typeof context?.release === "string" ? context.release.slice(0, 60) : null;
    },
    remove() {
      recorder?.stop();
      watch.disconnect();
      removeEventListener("message", onMessage);
      clearTimeout(timer);
      host.remove();
      delete page[MARK];
      if (page.Tara === api) delete page.Tara;
    },
  };
  // An element with id="Tara" also shows up as window.Tara. A page's own object is left alone.
  if (page.Tara === undefined || page.Tara instanceof Element) page.Tara = api;

  const begin = () => {
    if (page[MARK] !== true) return;
    mount();
    watch.observe(document.documentElement, { childList: true });
    if (check) open();
    dispatchEvent(new Event("tara:ready"));
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", begin, { once: true });
  else begin();
}

/** A single-page app may rewrite the address before this script runs, so look at the first address too. */
function checkCode() {
  const first = performance.getEntriesByType?.("navigation")[0]?.name;
  for (const address of [location.href, first]) {
    const code = address && new URL(address).searchParams.get("tara_check");
    if (code && /^[\w-]{4,100}$/.test(code)) return code;
  }
  return undefined;
}

try { start(); } catch { /* A problem in Tara must stay invisible to the page. */ }
