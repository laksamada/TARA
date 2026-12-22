import time

import pytest

from tara.repo import search
from tara.repo.base import Entry, Snapshot, blob_id


def snapshot(files, bulk=4000):
    data = {p: t.encode() for p, t in files.items()}
    return Snapshot("0" * 40, "main", [Entry(p, len(d), blob_id(d)) for p, d in data.items()],
                    lambda entries: {e.path: data[e.path] for e in entries}, bulk)


NOISE = {f"lib/util{n}.js": f"export const u{n} = value => value + {n};\n" for n in range(40)} | {
    "README.md": "Orders and payments, invoices and members.\n", "styles/orders.css": ".orders { color: red }\n",
    "test/orders.test.js": "test('orders', () => request('/api/orders/1/pay'))\n"}


def top(files, count=1, **given):
    return search.rank(snapshot(NOISE | files), search.clues(**given)).files[:count]


ROUTES = {
    "express": ("server/r1.js", "const router = Router();\nrouter.get('/', all);\nrouter.post('/:id/pay', pay);\nrouter.use('/orders', x);\n"),
    "express mounted": ("server/r1.js", "app.post(\"/api/orders/:orderId/pay\", handler)\n"),
    "fastapi": ("app/r1.py", "router = APIRouter(prefix='/orders')\n\n@router.post(\"/orders/{order_id}/pay\")\ndef go(order_id: int): ...\n"),
    "flask": ("app/r1.py", "@bp.route('/orders/<int:order_id>/pay', methods=['POST'])\ndef go(order_id): ...\n"),
    "django path": ("shop/r1.py", "urlpatterns = [path('orders/<int:pk>/pay', views.go), path('members/', views.x)]\n"),
    "django re_path": ("shop/r1.py", "urlpatterns = [re_path(r'^api/orders/(?P<pk>\\d+)/pay$', views.go)]\n"),
    "laravel": ("routes/r1.php", "Route::get('/members', X::class);\nRoute::post('/orders/{order}/pay', [C::class, 'go']);\n"),
    "rails": ("config/r1.rb", "Rails.application.routes.draw do\n  post '/api/orders/:id/pay', to: 'x#go'\nend\n"),
    "spring": ("src/R1.java", "@PostMapping(value = \"/api/orders/{id}/pay\")\npublic R go() {}\n"),
    "go": ("cmd/r1.go", "mux.HandleFunc(\"/api/orders/{id}/pay\", go)\n"),
    "next pages": ("pages/api/orders/[id]/pay.ts", "export default function h(req, res) {}\n"),
    "next app": ("src/app/(shop)/api/orders/[id]/pay/route.ts", "export async function POST() {}\n"),
    "sveltekit": ("src/routes/api/orders/[id]/pay/+server.ts", "export async function POST() {}\n"),
    "nuxt": ("server/routes/api/orders/[id]/pay.post.ts", "export default defineEventHandler(() => {})\n"),
    "remix": ("app/routes/api.orders.$id.pay.tsx", "export const action = () => null\n"),
}


@pytest.mark.parametrize("style", ROUTES)
def test_a_failed_request_leads_to_its_route(style):
    path, text = ROUTES[style]
    # The visitor's words point elsewhere on purpose.
    assert top({path: text, "src/members.js": "// anggota daftar\n"}, requests=[("POST", "/api/orders/:id/pay")],
               messages=["Daftar anggota tidak bisa dibuka"]) == [path]


def test_the_method_separates_two_routes():
    files = {"a/list.js": "app.get('/api/orders', list)\n", "b/create.js": "app.post('/api/orders', create)\n"}
    assert top(files, requests=[("POST", "/api/orders")]) == ["b/create.js"]
    assert top(files, requests=[("GET", "/api/orders")]) == ["a/list.js"]


def test_a_page_without_a_router():
    files = {"public/bayar.php": "<?php echo 1;\n", "public/lain.php": "<?php echo 'bayar bayar';\n"}
    assert top(files, pages=["/bayar.php"]) == ["public/bayar.php"]


def test_overlap():
    seg = search.segments
    asked = seg("/api/orders/:id/pay")
    assert search.overlap(asked, asked) > search.overlap(seg("/orders/{id}/pay"), asked) > search.overlap(seg("/:id/pay"), asked) > 0
    assert search.overlap(seg("/members"), asked) == search.overlap((), asked) == search.overlap(seg("/:a/:b"), asked) == 0
    assert search.overlap(seg("/x/api/orders/:id/pay"), asked) == 0
    assert seg("https://x.id/a/${id}/B?x=/c#d") == ("a", "*", "b") and seg("^a/(?P<x>\\d+)/$") == ("a", "*")


STACKS = {
    "chrome": "TypeError: x\n    at submit (https://toko.id/src/order/total.js:7:12)\n    at HTMLButtonElement.<anonymous> (/src/ui/button.js:3:1)",
    "firefox": "submit@https://toko.id/src/order/total.js:7:12\n@/src/ui/button.js:3:1",
    "webpack": "at submit (webpack-internal:///./src/order/total.js?ab12:7:12)",
    "python": "Traceback (most recent call last):\n  File \"/srv/app/src/ui/button.js\", line 3, in <module>\n  File \"/srv/app/src/order/total.js\", line 7, in submit\nKeyError: 'z'",
    "php": "PHP Fatal error: Uncaught Error in C:\\www\\src\\order\\total.js:7\nStack trace:\n#0 /www/src/ui/button.js(3): go()",
    "php on line": "Warning: x in /www/src/order/total.js on line 7",
    "csharp": "at Shop.Submit() in C:\\src\\order\\total.js:line 7",
}
TREE = {"src/order/total.js": "\n" * 6 + "const t = 1;\n", "src/ui/button.js": "\n\nclick()\n", "src/other/total.js": "x\n", "total.js": "y\n"}


@pytest.mark.parametrize("kind", STACKS)
def test_stack_frames_name_the_file_and_line(kind):
    given = {"traceback": STACKS[kind]} if kind in ("python", "php", "php on line", "csharp") else {"errors": [("TypeError: x", STACKS[kind])]}
    found = search.rank(snapshot(NOISE | TREE), search.clues(**given))
    assert found.files[0] == "src/order/total.js" and found.lines["src/order/total.js"][0] == 7
    assert {"path": "src/order/total.js", "line": 7, "text": "const t = 1;", "why": "baris dari stack"} in found.hits


@pytest.mark.parametrize("name", ["total-BxK2f9ab.js", "total.3f2a9c1e.js", "total.min.js", "total.3f2a9c1e.chunk.js", "total-CqXwAbZk.js", "total.js"])
def test_bundled_names_keep_the_original_name(name):
    files = {"src/order/total.tsx": "x\n", "src/order/subtotal.tsx": "x\n"}
    found = top(files, errors=[("TypeError: x", f"at a (/assets/{name}:1:4431)")])
    assert found == ["src/order/total.tsx"]


def test_an_opaque_bundle_says_nothing():
    found = search.rank(snapshot(NOISE), search.clues(errors=[("TypeError: x", "at a (/assets/index-BxK2f9ab.js:1:4431)")]))
    assert max(found.scores.values()) == 0 and found.hits == []


@pytest.mark.parametrize("message", ["Uncaught TypeError: Cannot read properties of undefined (reading 'ongkir')",
                                     "TypeError: undefined is not an object (evaluating 'order.ongkir')",
                                     "TypeError: can't access property \"ongkir\", order is undefined",
                                     "TypeError: order.ongkir is not a function", "KeyError: 'ongkir'", "Warning: Undefined array key \"ongkir\""])
def test_names_in_error_messages(message):
    files = {"src/a.js": "// ongkir\n", "src/b.js": "const x = 1;\nconst cost = order.ongkir.value;\n"}
    found = search.rank(snapshot(NOISE | files), search.clues(errors=[(message, None)]))
    assert set(found.files[:2]) == {"src/a.js", "src/b.js"} and any(h["path"] == "src/b.js" and h["line"] == 2 for h in found.hits)


def test_the_sites_own_error_text_is_found():
    files = {"src/z/stock.js": "throw new Error('Stok habis di gudang');\n"}
    assert top(files, errors=[("Uncaught Error: Stok habis di gudang", None)]) == ["src/z/stock.js"]


def test_function_names_and_table_columns():
    files = {"src/a.py": "# place the order, then place it again\n", "src/b.py": "def place(order):\n    return order\n",
             "src/c.py": "SQL = 'SELECT orders.ongkir FROM orders'\n"}
    trace = 'Traceback (most recent call last):\n  File "/app/gone.py", line 40, in place\nsqlite3.OperationalError: no such column: orders.ongkir'
    assert set(top(files, 2, traceback=trace)) == {"src/b.py", "src/c.py"}


def test_signals_outrank_words():
    files = {"src/keranjang.js": "// keranjang belanja kosong keranjang\n", "src/zz.js": "app.post('/api/voucher', go)\n"}
    said = ["Keranjang belanja kosong terus"]
    assert top(files, messages=said) == ["src/keranjang.js"]
    assert top(files, 2, messages=said, requests=[("POST", "/api/voucher")]) == ["src/zz.js", "src/keranjang.js"]


def test_a_matching_picture_does_not_end_the_search():
    files = {"img/orders.svg": "<svg/>", "src/z/deep/x.js": "app.post('/api/orders', go)\n"}
    found = search.rank(snapshot(NOISE | files), search.clues(requests=[("POST", "/api/orders")]))
    assert found.files[0] == "src/z/deep/x.js" and found.read == len(NOISE) + 1


def test_no_evidence_still_lists_code_first():
    found = search.rank(snapshot(NOISE | {"src/a.js": "x"}), search.clues())
    assert len(found.files) == len(NOISE) + 1 and found.files[0].endswith(".js") and found.hits == []


def test_hits_never_come_from_a_file_with_a_secret():
    key = "gh" + "p_" + "a1B2" * 8
    files = {"src/config.js": f"const key = '{key}';\nconst ongkir = order.ongkir;\n"}
    found = search.rank(snapshot(files), search.clues(errors=[("KeyError: 'ongkir'", None)]))
    assert found.files == ["src/config.js"] and found.hits == []


def test_large_repository_is_ranked_within_seconds():
    body = "".join(f"export function f{n}(order) {{ return order.items.map(i => i.id); }}\n" for n in range(60))
    files = {f"packages/p{n % 90}/src/m{n}.js": body for n in range(20000)}
    files["packages/p7/src/orders/handler.js"] = "router.post('/orders/:id/pay', pay)\n"
    snap = snapshot(files)
    start = time.perf_counter()
    found = search.rank(snap, search.clues(
        messages=["Tombol bayar pesanan tidak jalan waktu dibuka dari ponsel"], requests=[("POST", "/api/orders/:id/pay")],
        errors=[("TypeError: Cannot read properties of undefined (reading 'items')", "at f1 (/assets/m1.js:1:1)")]))
    assert time.perf_counter() - start < 8
    assert "packages/p7/src/orders/handler.js" in found.files[:3] and found.read <= snap.bulk and len(found.files) == 20001


@pytest.mark.parametrize("text", ["(" * 20000, "'" * 20000, "a." * 10000, "at " * 7000, "/a" * 10000 + ".js", "\"/" * 9000, "::" * 9000, "x:1" * 6000,
                                  "get(" * 5000, "File \"" * 4000, "a-" * 10000, " " * 20000 + "is not a"])
def test_hostile_text_stays_cheap(text):
    start = time.perf_counter()
    clue = search.clues(messages=[text], errors=[(text[:300], text[:2000])], requests=[("GET", "/" + text[:300])], pages=[text[:300]], traceback=text)
    search.rank(snapshot({"a.js": text, "b/get.js": text[:1900] + "\n" + text}), clue)
    assert time.perf_counter() - start < 3


def test_files_with_secrets_cannot_stretch_the_search(monkeypatch):
    files = {f"src/m{n}.js": "const ongkir = 1;\npassword = 'kopi-susu-99'\n" for n in range(400)}
    seen, real = [], search.policy.withheld
    monkeypatch.setattr(search.policy, "withheld", lambda path, text: seen.append(path) or real(path, text))
    found = search.rank(snapshot(files), search.clues(errors=[("KeyError: 'ongkir'", None)]))
    assert found.hits == [] and len(found.files) == 400 and len(seen) == search.SCANNED


def test_dumps_and_settings_never_become_hits():
    value = "kopi" + "Susu99Rahasia"
    files = {"db/toko.sql": "-- phpMyAdmin SQL Dump\nINSERT INTO users VALUES (1, 'budi@contoh.id', 'ongkir');\n",
             "config/bayar.yml": f"ongkir: 1\npassword: {value}\n", "src/a.js": "const x = order.ongkir;\n"}
    found = search.rank(snapshot(files), search.clues(errors=[("KeyError: 'ongkir'", None)]))
    assert {h["path"] for h in found.hits} == {"src/a.js"}
