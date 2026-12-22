"""What a report may carry. The browser cleans first; everything here assumes that it did not."""
import re
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints, ValidationError

from tara.core.flow import iso
from tara.core.text import clean_path, mask, tidy
from tara.core.web import Input

ERRORS, REQUESTS = 5, 10
ADDRESS = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]{1,30}://[^\s/?#()'\"<>]{0,255}([^\s()'\"<>]{0,2000})")
QUERY = re.compile(r"(?<=[\w/])\?[\w.%~\[\]-]{1,200}=[^\s'\")<>]{0,2000}")
POSITION = re.compile(r"(?::\d{1,8}){1,2}$")
NOTICE = "ResizeObserver loop"      # Browsers report this harmless layout notice as an uncaught error.


def _moment(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("time")
    moment = datetime.fromisoformat(value)
    try:
        return iso((moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp())
    except (OverflowError, OSError):
        raise ValueError("time") from None


def _newest(count):
    # Long lists are shortened, not refused: a noisy page must not cost the reporter their report.
    return BeforeValidator(lambda value: value[-count:] if isinstance(value, list) else value)


Moment = Annotated[str, BeforeValidator(_moment)]
Line = lambda size: Annotated[str, StringConstraints(max_length=size)]


class PageError(Input):
    message: Line(300)
    stack: Line(2000) | None = None
    at: Moment


class FailedRequest(Input):
    method: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3,10}$")]
    path: Line(500)
    status: Annotated[int, Field(ge=0, le=599)]
    at: Moment


class Signals(Input):
    page: Line(500) | None = None
    title: Line(200) | None = None
    browser: Line(80) = ""
    viewport: Annotated[str, StringConstraints(pattern=r"^(\d{1,5}x\d{1,5})?$")] = ""
    locale: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{0,35}$")] = ""
    release: Line(60) | None = None
    errors: Annotated[list[PageError], _newest(ERRORS)] = []
    requests: Annotated[list[FailedRequest], _newest(REQUESTS)] = []


def _fits(kind, item):
    try:
        kind.model_validate(item)
    except ValidationError:
        return False
    return True


def lenient(value):
    """Leave out what does not fit. An odd technical detail must not cost the reporter their report."""
    if not isinstance(value, dict):
        return None
    kept = dict(value)
    for name, kind in (("errors", PageError), ("requests", FailedRequest)):
        if isinstance(kept.get(name), list):
            kept[name] = [item for item in kept[name] if _fits(kind, item)]
    try:
        return Signals.model_validate(kept)
    except ValidationError as refused:
        bad = {error["loc"][0] for error in refused.errors()}
        return Signals.model_validate({name: part for name, part in kept.items() if name not in bad})


def path_only(value):
    """Accept a path or a full address and keep the cleaned path."""
    match = ADDRESS.match(value.strip())
    path = tidy(match[1] if match else value, lines=False)
    return clean_path(path if path.startswith("/") else "/" + path)


def scrub(text):
    """Keep file names and line numbers in a stack, drop hosts, queries, identifiers and private text."""
    def shorten(match):
        rest = match[1]
        place = POSITION.search(rest)
        return clean_path(rest[:place.start()] if place else rest) + (place[0] if place else "")
    return mask(QUERY.sub("", ADDRESS.sub(shorten, tidy(text))))[0]


def clean(signals, *, technical=True):
    """Return the stored form. Projects that switched capture off keep no errors or requests."""
    line = lambda text, size: mask(tidy(text, lines=False))[0][:size]
    errors = [{"message": scrub(e.message)[:300], "stack": scrub(e.stack)[:2000] if e.stack else None, "at": e.at}
              for e in signals.errors if not e.message.startswith(NOTICE)] if technical else []
    requests = [{"method": r.method, "path": path_only(r.path), "status": r.status, "at": r.at}
                for r in signals.requests if r.status == 0 or r.status >= 400] if technical else []
    return {"page": path_only(signals.page) if signals.page else "",
            "title": line(signals.title, 200) or None if signals.title else None,
            "browser": line(signals.browser, 80), "viewport": signals.viewport, "locale": signals.locale,
            "release": line(signals.release, 60) or None if signals.release else None,
            "errors": errors, "requests": requests}
