import type { Ticket } from "./types";

export type Boot = {
  mode: "frame" | "hosted" | "receipt" | "closed"; key: string; site: string; token: string; origin: string; capture: boolean;
  /** False when the site has no secret, so the server ignores every token. */
  identity?: boolean;
};
export const app = document.getElementById("app")!;
export const boot = JSON.parse(app.dataset.boot!) as Boot;

type Child = Node | string | null | false | undefined;
/** Everything from a reporter, a page or staff goes through text nodes. Nothing is parsed as HTML. */
export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K, props: Partial<HTMLElementTagNameMap[K]> | null = null, ...kids: Child[]
): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter(kid => kid !== null && kid !== false && kid !== undefined) as (Node | string)[]);
  return node;
}

export class Problem extends Error {
  constructor(message: string, readonly code = "", readonly status = 0) { super(message); }
}

export async function call<T>(path: string, body: object): Promise<T> {
  let response: Response;
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 20_000);
  try {
    response = await fetch(path, {
      method: "POST", headers: { "Content-Type": "application/json" }, credentials: "omit",
      body: JSON.stringify(body), signal: abort.signal,
    });
    const data = await response.json().catch(() => null);
    if (response.ok && data) return data as T;
    throw new Problem(data?.detail ?? "Tara belum bisa menjawab. Coba lagi sebentar lagi.", data?.code, response.status);
  } catch (error) {
    if (error instanceof Problem) throw error;
    throw new Problem("Belum terkirim karena koneksi terputus. Tulisanmu masih ada, coba kirim lagi.", "offline");
  } finally {
    clearTimeout(timer);
  }
}

export const words = (error: unknown) =>
  error instanceof Problem ? error.message : "Ada yang tidak beres di formulir ini. Muat ulang halaman, lalu coba lagi.";

/** Some browsers block storage inside a frame. The form then works without memory. */
export function stored<T>(area: "localStorage" | "sessionStorage", key: string, fallback: T) {
  return {
    get(): T {
      try { return JSON.parse(window[area].getItem(key) ?? "null") ?? fallback; } catch { return fallback; }
    },
    set(value: T | null) {
      try {
        if (value === null) window[area].removeItem(key);
        else window[area].setItem(key, JSON.stringify(value));
        return true;
      } catch { return false; }
    },
  };
}

export type Kept = { receipt: string; id: string; key: string; at: string; sub?: string };
const shelf = stored<Kept[]>("localStorage", "tara:receipts", []);
export const receipts = {
  all: () => { const list = shelf.get(); return Array.isArray(list) ? list.filter(item => item?.receipt && item.id) : []; },
  /** False when this browser keeps nothing. */
  add(item: Kept) { return shelf.set([item, ...receipts.all().filter(old => old.id !== item.id)].slice(0, 20)); },
  drop(match: (item: Kept) => boolean) { shelf.set(receipts.all().filter(item => !match(item))); },
};

export function tell(type: string, data: object = {}) {
  if (parent !== window && boot.origin) parent.postMessage({ source: "tara", v: 1, type, ...data }, boot.origin);
}

const clock = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short" });
export const when = (iso: string) => clock.format(new Date(iso));

/** A button that cannot be pressed twice while its work is running. */
export function action(label: string, work: () => Promise<void>, className = "main") {
  const button = h("button", { type: "button", className }, label);
  button.addEventListener("click", () => void busy(button, work));
  return button;
}

export async function busy(button: HTMLButtonElement, work: () => Promise<void>, label = "Mengirim…") {
  if (button.getAttribute("aria-disabled")) return;
  const before = button.textContent;
  button.setAttribute("aria-disabled", "true");
  button.textContent = label;
  try { await work(); } finally {
    button.removeAttribute("aria-disabled");
    button.textContent = before;
  }
}

export type Listed = Ticket & { receipt: string | null };
