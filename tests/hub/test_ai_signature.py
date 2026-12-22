import time

import pytest

from tara.ai.signature import signature, top_frame

from .test_ai_helpers import error, failure

CHROME = "TypeError: x is not a function\n at bayar (/assets/checkout-Bk3xD2a9.js:10:5)\n at HTMLButtonElement.<anonymous> (/app.js:1:2)"
FIREFOX = "bayar@/assets/checkout-Zz81Qq0c.js:99:7\n@/app.js:1:2"


def sign(requests=(), errors=(), page="/bayar"):
    return signature({"page": page, "requests": list(requests), "errors": list(errors)})


@pytest.mark.parametrize("status", [400, 405, 410, 500, 502, 503])
def test_a_failed_request_is_the_first_choice(status):
    assert sign([failure(status)], [error("TypeError: x")]) == f"POST /api/pesanan {status}"


@pytest.mark.parametrize("status", [0, 401, 403, 404, 409, 422, 429])
def test_deliberate_refusals_prove_no_fault(status):
    assert sign([failure(status)]) is None


def test_first_telling_request_wins():
    assert sign([failure(404), failure(500, "/b"), failure(500, "/a")]) == "POST /b 500"


def test_identifiers_do_not_split_a_problem():
    assert sign([failure(500, "/api/orders/123456")]) == sign([failure(500, "/api/orders/998877?x=1")])
    assert sign(errors=[error("Uncaught Error: order 123 missing", CHROME)]) == sign(errors=[error("Error: order 98 missing", CHROME)])


def test_browser_build_and_position_do_not_split_a_problem():
    one, two = (sign(errors=[error("TypeError: x is not a function", stack)]) for stack in (CHROME, FIREFOX))
    assert one == two == "TypeError: x is not a function @ /assets/checkout.js"


@pytest.mark.parametrize("one,two", [("index-BkxDaQzR.js", "index-CfTrWqLm.js"), ("index-Bk3xD2a9.js", "index-Ab-dEf_g.js")])
def test_a_rebuild_does_not_change_the_signature(one, two):
    frames = [top_frame(f"at f (/assets/{name}:1:2)") for name in (one, two)]
    assert frames == ["/assets/index.js"] * 2


@pytest.mark.parametrize("name", ["cart-overview.js", "a-big-item.js", "checkout.js", "toko.min.js"])
def test_ordinary_file_names_stay_whole(name):
    assert top_frame(f"at f (/js/{name}:1:2)") == "/js/" + name


def test_a_removed_file_name_does_not_merge_pages():
    stack = "at f (/_next/static/chunks/pages/:id:1:2)"
    marks = {sign(errors=[error("TypeError: a", stack)], page=page) for page in ("/bayar", "/profil")}
    assert marks == {f"TypeError: a @ {page} /_next/static/chunks/pages/:id" for page in ("/bayar", "/profil")}


def test_different_faults_stay_apart():
    marks = {sign(errors=[error("TypeError: a", CHROME)]), sign(errors=[error("TypeError: b", CHROME)]),
             sign(errors=[error("TypeError: a", CHROME.replace("checkout", "cart"))]),
             sign(errors=[error("TypeError: a")]), sign(errors=[error("TypeError: a")], page="/lain"),
             sign([failure(500)]), sign([failure(500, method="GET")]), sign([failure(502)])}
    assert len(marks) == 8


def test_opaque_errors_are_not_proof():
    assert sign(errors=[error("Script error.")]) is None and sign(errors=[error("")]) is None
    assert signature(None) is None and signature({}) is None
    assert sign(errors=[error("Script error."), error("RangeError: y")]) == "RangeError: y @ /bayar"


def test_frames():
    assert top_frame(None) is None and top_frame("Error: at noon 12:30") is None
    assert top_frame(" at <anonymous>:1:2\n at /js/toko.js:4:1") == "/js/toko.js"
    assert top_frame("at async muat (/js/toko.min.js:4)") == "/js/toko.min.js"


def test_hostile_input_is_quick_and_bounded():
    start = time.monotonic()
    for text in ("a" * 2000, "at (" * 500, "@" * 2000, ":1" * 1000, "1a" * 1000, "at " + " " * 1990 + ":1", "a-1" * 660):
        assert len(sign(errors=[error(text[:300], text)]) or "") <= 300
    assert len(sign([failure(500, "/" + "a/" * 250)])) <= 300
    assert time.monotonic() - start < 1
