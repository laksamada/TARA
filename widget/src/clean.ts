/** The browser half of the rules in tara/core/text.py and tara/intake/signals.py. The server repeats them. */
const identifying = (part: string) =>
  part.length > 24 || /@|%40|\d{4,}|^\d+$/i.test(part) ||
  (/^[0-9a-f]{8,}$/i.test(part) && /\d/.test(part)) ||
  (/^[a-z]{1,6}[-_](?=\w*\d)\w{3,}$/i.test(part) && !/^v[-_]?\d{1,2}$/i.test(part));

export function cleanPath(path: string) {
  const parts = path.split(/[?#]/)[0].slice(0, 500).split("/");
  return (parts.map(part => (identifying(part) ? ":id" : part)).join("/") || "/").slice(0, 300);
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
