"""The page, the repository, the repaired script and the scripted answer must describe the same fault."""
import json
import shutil
import subprocess

import pytest

from tara.core.settings import ROOT
from tara.repo import edits, policy, sources
from tara.repo.base import RepoError
from tara.repo.sources import Sample

from .test_repo_helpers import root, settings  # noqa: F401

FOLDER = ROOT / "tara" / "repo" / "sample"
text = lambda path: (FOLDER / path).read_bytes().replace(b"\r\n", b"\n").decode()
ITEMS = [{"id": "gelas", "name": "Gelas", "price": 45000, "quantity": 2}, {"id": "teh", "name": "Teh", "price": 32000, "quantity": 1},
         {"id": "nampan", "name": "Nampan", "price": 88000, "quantity": 1}]


def node(program, cwd=None):
    done = subprocess.run(["node", "--input-type=module", "-e", program], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert done.returncode == 0, done.stderr
    return done.stdout


def pressed(path):
    """What the page would see without and with a voucher."""
    program = f"""const {{ checkout }} = await import({json.dumps((FOLDER / path).as_uri())});
        const say = voucher => {{ try {{ return checkout({{ items: {json.dumps(ITEMS)}, voucher }}).total }} catch (e) {{ return String(e) }} }};
        console.log(JSON.stringify([say(null), say({{ code: "HEMAT10", percent: 10 }})]));"""
    return json.loads(node(program))


def test_snapshot(settings, tmp_path, monkeypatch):
    snap = Sample(settings, "main").snapshot()
    paths = [e.path for e in snap.files()]
    assert 8 <= len(paths) <= 12 and {"README.md", "package.json", "server/index.js", "src/checkout.js", "test/cart.test.js"} <= set(paths)
    assert len(snap.commit) == 40 and Sample(settings, "main").snapshot(snap.commit).commit == snap.commit
    with pytest.raises(RepoError):
        Sample(settings, "main").snapshot("0" * 40)
    assert all(policy.withheld(p, t) is None for p, t in snap.texts(paths).items())
    # Line endings of the checkout do not matter. Contents do.
    shutil.copytree(FOLDER / "repo", tmp_path / "copy")
    monkeypatch.setattr(sources, "SAMPLE", tmp_path / "copy")
    file = tmp_path / "copy/src/cart.js"
    file.write_bytes(file.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    source = Sample(settings, "main")
    assert source.snapshot().commit == snap.commit
    file.write_bytes(file.read_bytes() + b"// changed\n")
    head, blobs = source.blobs(["src/cart.js", "src/checkout.js", "x.js"])
    assert head != snap.commit and blobs["src/cart.js"] != snap.blobs["src/cart.js"]
    assert blobs["src/checkout.js"] == snap.blobs["src/checkout.js"] and blobs["x.js"] is None


def test_the_button_fails_until_the_repair():
    error = "TypeError: Cannot read properties of undefined (reading 'percent')"
    assert pressed("repo/src/checkout.js") == [error, error]
    assert pressed("fixed/checkout.js") == [210000, 189000]
    assert "import" not in text("repo/src/checkout.js") and error in text("README.md")


def test_the_repaired_shop_and_its_server_agree():
    base = (FOLDER / "repo").as_uri()
    program = f"""const cart = await import("{base}/src/cart.js"), {{ place }} = await import("{base}/server/orders.js");
        const {{ checkout }} = await import("{(FOLDER / 'fixed/checkout.js').as_uri()}");
        cart.add("gelas", 2); const first = place({{ ...checkout(cart.readCart()), voucher: null }});
        cart.useVoucher("hemat10"); const second = place({{ ...checkout(cart.readCart()), voucher: "HEMAT10" }});
        console.log(JSON.stringify([first.total, second.total]));"""
    assert json.loads(node(program)) == [90000, 81000]
    done = subprocess.run(["node", "--test"], cwd=FOLDER / "repo", capture_output=True, timeout=60)
    assert done.returncode == 0


def test_the_scripted_edit_is_the_repair():
    [entry] = json.loads(text("answers.json"))
    answer = entry["diagnosis"]
    # The page has one switch for its only voucher, so nobody can type another code.
    assert not any("kode voucher" in test for test in answer["tests"])
    assert entry["find"] in text("repo/src/checkout.js") and entry["find"] not in text("fixed/checkout.js")
    patch = edits.build({"src/checkout.js": text("repo/src/checkout.js")}, answer["edits"])
    assert patch.texts == {"src/checkout.js": text("fixed/checkout.js")} and patch.files[0]["sensitive"] is True
    for cited in answer["citations"]:
        assert text("repo/" + cited["path"]).split("\n")[cited["line"] - 1].strip() == cited["snippet"]


def test_shared_code_does_not_know_the_sample():
    """Search and analysis must work the same for any repository."""
    known = ("toko-contoh", "HEMAT10", "gelas", "nampan", "discount", "readCart", "checkout.js", "voucher")
    for folder in ("repo", "analysis"):
        for file in (ROOT / "tara" / folder).glob("*.py"):
            source = file.read_text(encoding="utf-8")
            assert [k for k in known if k.lower() in source.lower()] == [], file.name
