"""Only an explicitly pinned block of our own demo source may appear on a ticket."""
import hashlib
import inspect
from pathlib import Path

from tara.contracts import Denied


def reviewed(function, module, digest, needle):
    path = Path(inspect.getsourcefile(function)).resolve()
    if path != Path(__file__).parent.resolve() / module:
        raise Denied()
    lines, first = inspect.getsourcelines(function)
    code = "".join(lines).strip()
    if hashlib.sha256(code.encode()).hexdigest() != digest:
        raise Denied()
    hit = next(i for i, line in enumerate(lines) if needle in line)
    return dict(file="workapps/" + module, line=first, highlight=first+hit, snippet=code)
