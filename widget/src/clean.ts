/** The browser half of the rules in tara/core/text.py and tara/intake/signals.py. The server repeats them. */
const identifying = (part: string) =>
  part.length > 24 || /[=;@]|%40|\d{4,}|^\d+$/i.test(part) ||
  (/^[0-9a-f]{8,}$/i.test(part) && /\d/.test(part)) ||
  (/^[a-z]{1,6}[-_](?=\w*\d)\w{3,}$/i.test(part) && !/^v[-_]?\d{1,2}$/i.test(part));

// What follows these names in an address is a key that opens something, unless it is a file of the site itself.
const OPENS = /^(?:reset|reset-password|atur-sandi|invite|undangan|verify|verifikasi|magic|token|konfirmasi)$/i;
const SCRIPT = /\.(?:[cm]?[jt]sx?|vue|svelte|php|py|rb|css|html?)$/i;
const opening = (part: string, before = "") => OPENS.test(before) && part.length >= 6 && /[\dA-Z]/.test(part) && !SCRIPT.test(part);

export function cleanPath(path: string) {
  const parts = path.split(/[?#]/)[0].slice(0, 500).split("/");
  return (parts.map((part, index) => (identifying(part) || opening(part, parts[index - 1]) ? ":id" : part)).join("/") || "/").slice(0, 300);
}

/** Replace full addresses in an error or stack with cleaned paths, keeping line and column. */
export function shorten(text: string) {
  return text
    .replace(/\b[a-z][a-z0-9+.-]{1,30}:\/\/[^\s/?#()'"<>]{0,255}([^\s()'"<>]{0,2000})/gi, (_, rest: string) => {
      const place = /(?::\d{1,8}){1,2}$/.exec(rest)?.[0] ?? "";
      return cleanPath(rest.slice(0, rest.length - place.length)) + place;
    })
    .replace(/([\w/])\?[\w.%~[\]-]{1,200}=[^\s'")<>]{0,2000}/g, "$1");
}
