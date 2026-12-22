import { cleanPath, shorten } from "./clean";
import type { FailedRequest, PageError } from "./types";

const now = () => new Date().toISOString();

/**
 * Remembers recent failures in memory. Every hook calls the original first with the same arguments,
 * never throws, and can be switched off.
 */
export function record(origin: string, noticed: () => void) {
  let errors: { message: string; stack: string; at: string }[] = [];
  let requests: FailedRequest[] = [];
  let off = false;
  const undo: (() => void)[] = [];

  const quietly = (work: () => void) => {
    if (!off) try { work(); } catch { /* The page matters more than the record. */ }
  };

  const failed = (message: string, stack: unknown) => {
    // A page stuck in an error loop repeats one line. Keep the other four useful.
    if (errors[errors.length - 1]?.message === message) return;
    // A failed fetch passes through this file. That line would hide the place in the page that called it.
    const lines = typeof stack === "string" ? stack.slice(0, 6000).split("\n").filter(line => !line.includes(origin + "/widget/")) : [];
    errors.push({ message, stack: lines.join("\n"), at: now() });
    if (errors.length > 5) errors.shift();
    noticed();
  };

  const onError = (event: ErrorEvent) => quietly(() => {
    // Browsers report a harmless layout delay as an error. It would tie unrelated reports together.
    if (!event.message || /^ResizeObserver loop/.test(event.message) || event.filename?.startsWith(origin + "/widget/")) return;
    const error = event.error;
    failed((error instanceof Error ? `${error.name}: ${error.message}` : event.message).slice(0, 1000), error?.stack);
  });
  const onRejection = (event: PromiseRejectionEvent) => quietly(() => {
    const reason = event.reason;
    // Any other object may hold customer data, so only its existence is noted.
    failed((reason instanceof Error ? `${reason.name}: ${reason.message}`
      : typeof reason === "string" ? reason : "Unhandled promise rejection").slice(0, 1000), reason?.stack);
  });
  addEventListener("error", onError);
  addEventListener("unhandledrejection", onRejection);
  undo.push(() => {
    removeEventListener("error", onError);
    removeEventListener("unhandledrejection", onRejection);
  });

  const request = (method: unknown, address: unknown, status: number) => {
    const url = new URL(String(address), document.baseURI);
    // Some servers answer with numbers above 599, which Tara does not accept.
    if (!/^https?:$/.test(url.protocol) || status > 599) return;
    if (url.origin === origin && /^\/(widget|frame|intake)\//.test(url.pathname)) return;
    const verb = String(method || "GET").toUpperCase();
    requests.push({ method: /^[A-Z]{3,10}$/.test(verb) ? verb : "GET", path: cleanPath(url.pathname), status, at: now() });
    if (requests.length > 10) requests.shift();
    noticed();
  };

  quietly(() => {
    const original = window.fetch;
    if (typeof original !== "function") return;
    const wrapped = function (this: unknown, ...args: Parameters<typeof fetch>) {
      const result = original.apply(this as Window, args);
      if (off) return result;
      const [target, options] = args;
      const note = (status: number) => quietly(() => {
        const asked = target instanceof Request ? target : null;
        request(options?.method ?? asked?.method, asked ? asked.url : target, status);
      });
      const good = (response: Response) => {
        if (response?.status >= 400) note(response.status);
        return response;
      };
      const bad = (reason: unknown) => {
        // The page stopped this request itself, possibly with a reason of its own.
        const signal = options?.signal ?? (target instanceof Request ? target.signal : null);
        if (!signal?.aborted && (reason as Error)?.name !== "AbortError") note(0);
      };
      try {
        // Following a plain promise and passing its result on keeps "unhandled rejection" working for the page.
        // A promise with extras, for example from another patched fetch, is returned as it is.
        if (result instanceof Promise && !Object.keys(result).length) {
          return result.then(good, (reason: unknown) => { bad(reason); throw reason; });
        }
        result.then(good, bad);
      } catch { /* Not a promise. The page asked for this value, so it gets it. */ }
      return result;
    } as typeof fetch;
    window.fetch = wrapped;
    undo.push(() => { if (window.fetch === wrapped) window.fetch = original; });
  });

  quietly(() => {
    const type = XMLHttpRequest.prototype;
    const original = type.open;
    const calls = new WeakMap<XMLHttpRequest, [unknown, unknown]>();
    const wrapped = function (this: XMLHttpRequest, ...args: [string, string | URL]) {
      const result = original.apply(this, args as never);
      quietly(() => {
        const known = calls.has(this);
        calls.set(this, args);
        if (known) return;
        const note = (event: Event) => quietly(() => {
          const status = event.type === "load" ? this.status : 0;
          if (event.type === "load" && status < 400) return;
          const [method, address] = calls.get(this)!;
          request(method, address, status);
        });
        for (const name of ["load", "error", "timeout"]) this.addEventListener(name, note);
      });
      return result;
    } as typeof type.open;
    type.open = wrapped;
    undo.push(() => { if (type.open === wrapped) type.open = original; });
  });

  return {
    errors: (): PageError[] => errors.map(({ message, stack, at }) => ({
      message: shorten(message).slice(0, 300), stack: shorten(stack).slice(0, 2000) || null, at,
    })),
    requests: () => requests.slice(),
    /** Failures up to this moment belong to a report that was sent. */
    forget(until: string) {
      const later = ({ at }: { at: string }) => at > until;
      errors = errors.filter(later);
      requests = requests.filter(later);
    },
    stop() { off = true; undo.forEach(step => { try { step(); } catch { /* Already replaced by the page. */ } }); },
  };
}
