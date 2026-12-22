"""The technical fingerprint of a report. Two reports share a problem only when this text is equal."""
import re

from tara.core.text import clean_path, tidy

# Refusals the site gives on purpose: sign-in, permission, missing page, conflict, validation and rate limits.
IGNORED = {401, 403, 404, 409, 422, 429}
METHOD = re.compile(r"[A-Z]{3,10}")
POSITION = re.compile(r":\d{1,8}(?::\d{1,8})?\)?$")
# Vite writes eight base64url characters, often without a digit and sometimes with a hyphen.
BUILD = re.compile(r"[.-](?:(?=[A-Za-z_]*\d)[A-Za-z0-9_]{6,}|(?=[^.]*[A-Z0-9])[A-Za-z0-9_-]{8})(?=\.[a-z]{2,4}$)")
IDENTIFIER = re.compile(r"\b(?=[A-Za-z-]*\d)[0-9A-Fa-f]{8}[0-9A-Fa-f-]*\b")
SIZE = 300


def telling(request):
    """A failed request that points at a fault instead of a deliberate refusal."""
    return request["status"] >= 400 and request["status"] not in IGNORED


def top_frame(stack):
    """File of the first stack frame, without position or build hash. Works for Chrome, Firefox and Safari."""
    for line in (stack or "").split("\n"):
        line = line.strip()
        place = POSITION.search(line)
        if place and (line.startswith("at ") or "@" in line):
            path = re.split(r"[\s(@]", line[:place.start()])[-1]
            if path and not path.startswith("<"):
                return BUILD.sub("", clean_path(path))
    return None


def message_shape(message):
    """Drop what changes between two occurrences of the same error."""
    text = re.sub(r"^(?:Uncaught(?: \(in promise\))? )+", "", tidy(message, lines=False))
    return re.sub(r"\d+", "N", IDENTIFIER.sub("N", text))


def signature(signals):
    """Return the fingerprint, or None when the signals prove nothing about the cause."""
    if not signals:
        return None
    for request in signals.get("requests", []):
        if telling(request) and METHOD.fullmatch(request["method"]):
            return f"{request['method']} {clean_path(request['path'])} {request['status']}"[:SIZE]
    for error in signals.get("errors", []):
        shape, frame = message_shape(error["message"]), top_frame(error.get("stack"))
        if frame is None and re.fullmatch(r"(?i)script error\.?|", shape):
            continue    # Browsers hide errors of scripts from other sites. Unrelated faults all look like this.
        # Without a file name, the page keeps equal messages from different places apart.
        page = clean_path(signals.get("page") or "/")
        place = page if frame is None else f"{page} {frame}" if frame.endswith("/:id") else frame
        return f"{shape[:SIZE - 100]} @ {place[:90]}"
    return None
