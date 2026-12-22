import subprocess
import sys

import pytest

from tara.core import flow, jobs
from tara.core.db import Database
from tara.core.settings import ROOT, Settings, origin_of
from tara.core.text import clean_path, mask, only_masks, secrets_in, tidy
from tara.core.web import read_frame, sign_frame, Refused


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "hub.db")
    with database.write() as d:
        d.execute("INSERT INTO orgs VALUES('o','Org',1)")
        d.execute("INSERT INTO users VALUES('u','a@b.co','Ani',x'00',x'00',1)")
        d.execute("INSERT INTO projects(id,org_id,name,site_key,contact_id,created) VALUES('p','o','Toko','pk','u',1)")
    return database


def ticket(database, key, **extra):
    values = dict(id=key, org_id="o", project_id="p", nonce=key, input_hash="x", receipt=key, message="rusak",
                  created=1, updated=1, **extra)
    with database.write() as d:
        d.execute(f"INSERT INTO tickets({','.join(values)}) VALUES({','.join('?' * len(values))})", tuple(values.values()))


def row(database, table, key):
    with database.read() as d:
        return dict(d.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone())


def test_hub_packages_do_not_depend_on_the_old_applications():
    code = ("import sys,pkgutil,importlib,tara\n"
            "for p in ('core','hub','intake','ai','repo','analysis'):\n"
            "  m=importlib.import_module('tara.'+p)\n"
            "  [importlib.import_module(i.name) for i in pkgutil.walk_packages(m.__path__,m.__name__+'.')]\n"
            "bad=[m for m in sys.modules if m.split('.')[0] in ('shop','workapps','backend','simulator') or m in "
            "('tara.api','tara.engine','tara.ops','tara.policy','tara.scope','tara.contracts')]\n"
            "assert not bad, bad")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("text", [
    "DB_PASSWORD=hunter2xyz", "POSTGRES_PASS=abc123def", "client_secret: 'q8r7t6y5'", "key AKIAIOSFODNN7EXAMPLE x",
    '"api_key": "a1b2c3d4e5"', "Authorization: Bearer abc123def456ghi789", "postgres://admin:s3cret@db.example/app",
    "-----BEGIN RSA PRIVATE KEY-----", "ghp_" + "a1B2" * 9, "password = \"letmein-now\""])
def test_secrets_are_found_and_masked(text):
    assert secrets_in("x = 1\n" + text) == [2]
    assert "rahasia" in mask(text)[1]


@pytest.mark.parametrize("text", [
    "password = os.environ['DB_PASSWORD']", "token = request.headers.get('x')", "secret=settings.secret,",
    "password: str", "def login(email, password):", "api_key = config.api_key", "if (password === confirm) {",
    "const token = await getToken()", "password=password", "PASSWORD_MIN = 10", "client_secret: process.env.SECRET"])
def test_ordinary_code_is_not_a_secret(text):
    assert secrets_in(text) == []


def test_reports_are_masked_and_kept():
    text, kinds = mask("Email budi@contoh.id, buka https://x.test/a?b=1, telepon 0812-3456-7890, password: contoh123")
    assert kinds == ["email", "tautan", "nomor", "rahasia"]
    assert not any(v in text for v in ("budi", "x.test", "0812", "contoh123")) and "Email" in text
    assert mask("Saya klik bayar tapi tidak terjadi apa-apa") == ("Saya klik bayar tapi tidak terjadi apa-apa", [])
    assert mask("Total Rp1.250.000 jadi salah, harusnya 450000")[1] == []
    assert only_masks(mask("a@b.com https://x.test")[0]) and not only_masks("tidak bisa [email disamarkan]")


@pytest.mark.parametrize("text,value", [
    ("otp nya 771204", "771204"), ("otpnya 771204 kok ditolak", "771204"), ("kode otp saya 771204", "771204"),
    ("pin saya 1234", "1234"), ("password saya kopi99", "kopi99"), ("my password is hunter2", "hunter2")])
def test_casually_written_secrets_are_masked(text, value):
    masked, kinds = mask(text)
    assert value not in masked and kinds == ["rahasia"]


@pytest.mark.parametrize("text", ["lupa password jadi tidak bisa masuk", "form password error 500 terus",
                                  "ganti password gagal 3 kali", "OTP tidak masuk sejak jam 10"])
def test_password_problems_stay_readable(text):
    assert mask(text) == (text, [])


def test_hidden_characters_are_removed():
    assert tidy("a\u200bb\u202e c\r\n\r\n\r\n\r\nd  e") == "ab c\n\nd e"


def test_paths_lose_identifiers():
    assert clean_path("/users/budi@x.id/orders/8812?token=1#a") == "/users/:id/orders/:id"
    assert clean_path("/reset/9f8e7d6c5b4a39281716") == "/reset/:id"
    assert clean_path("/api/v1/checkout") == "/api/v1/checkout"
    assert clean_path("") == "/"


@pytest.mark.parametrize("bad", ["toko.id", "https://a.id/x", "https://*.id", "ftp://a.id", "https://u:p@a.id", "javascript:1"])
def test_bad_origins(bad):
    with pytest.raises(ValueError):
        origin_of(bad)


def test_public_settings_are_strict(tmp_path):
    assert origin_of("HTTPS://Toko.id:443/") == "https://toko.id"
    for extra in (dict(hub_origin="https://a.id", intake_origin="https://a.id"),
                  dict(hub_origin="http://a.id", intake_origin="https://b.id"),
                  dict(hub_origin="https://a.id", intake_origin="https://b.id", kit=True),
                  dict(hub_origin="https://a.id", intake_origin="https://b.id", triage_route="scripted"),
                  dict(local_model_url="http://models.example/v1"), dict(local_model_url="http://169.254.169.254/v1")):
        with pytest.raises(ValueError):
            Settings(tmp_path, **extra)


def test_frame_token_is_bound(tmp_path):
    key = Settings(tmp_path).signing_key()
    assert key == Settings(tmp_path).signing_key() and len(key) > 40
    value = sign_frame(key, "pk", "https://a.id", now=100)
    assert read_frame(key, value, "pk", now=101) == "https://a.id"
    for args in ((key, value, "other", 101), (key, value, "pk", 9000), (b"x" * 32, value, "pk", 101), (key, "a.b", "pk", 1)):
        with pytest.raises(Refused):
            read_frame(*args)


def test_audit_and_proposals_cannot_be_rewritten(db):
    with db.write() as d:
        flow.audit(d, 1, "o", "x", "y")
    for sql in ("UPDATE audit SET actor='z'", "DELETE FROM audit"):
        with pytest.raises(Exception, match="append-only"), db.write() as d:
            d.execute(sql)


def test_one_problem_per_signature_and_honest_closing(db):
    for key in ("a", "b", "c"):
        ticket(db, key)
    with db.write() as d:
        one = flow.to_problem(d, 2, d.execute("SELECT * FROM tickets WHERE id='a'").fetchone(), title="T", signature="S")
        two = flow.to_problem(d, 2, d.execute("SELECT * FROM tickets WHERE id='b'").fetchone(), title="T", signature="S")
        other = flow.to_problem(d, 2, d.execute("SELECT * FROM tickets WHERE id='c'").fetchone(), title="T")
    assert one == two != other
    with db.write() as d:
        flow.release(d, 3, d.execute("SELECT * FROM problems WHERE id=?", (one,)).fetchone(), "Ani", "2")
    assert row(db, "problems", one)["status"] == "released" and row(db, "tickets", "a")["status"] == "released"
    with db.write() as d:
        assert flow.expire(d, 4) == 0
        flow.confirm(d, 4, d.execute("SELECT * FROM tickets WHERE id='a'").fetchone(), True)
    assert row(db, "problems", one)["status"] == "verified"
    with db.write() as d:
        flow.confirm(d, 5, d.execute("SELECT * FROM tickets WHERE id='b'").fetchone(), False)
    assert (row(db, "problems", one)["status"], row(db, "problems", one)["regressions"]) == ("open", 1)
    assert row(db, "tickets", "b")["status"] == "code"


def test_silence_is_not_success(db):
    ticket(db, "a")
    with db.write() as d:
        key = flow.to_problem(d, 2, d.execute("SELECT * FROM tickets WHERE id='a'").fetchone(), title="T")
        flow.release(d, 3, d.execute("SELECT * FROM problems WHERE id=?", (key,)).fetchone(), "Ani")
        assert flow.expire(d, 3 + flow.WAIT) == 1
    assert row(db, "tickets", "a")["status"] == "unconfirmed" and row(db, "problems", key)["status"] == "released"


def test_jobs_lease_cancel_and_fail_visibly(db):
    now = [100.0]
    clock = lambda: now[0]
    with db.write() as d:
        key = flow.enqueue(d, 1, "triage", "a", "o", "p")
        assert flow.enqueue(d, 1, "triage", "a", "o", "p") is None
    job = jobs.claim(db, "triage", clock)
    assert job["id"] == key and jobs.claim(db, "triage", clock) is None and jobs.claim(db, "analysis", clock) is None
    now[0] += 200
    again = jobs.claim(db, "triage", clock)
    assert again["attempt"] == 2
    with pytest.raises(jobs.Cancelled):
        job.stage("x")
    with db.write() as d:
        jobs.cancel(d, now[0], key, "Ani")
    with pytest.raises(jobs.Cancelled):
        again.stage("x")
    with db.write() as d:
        flow.enqueue(d, 1, "triage", "b", "o", "p")
    seen = []
    assert jobs.work(db, "triage", clock, lambda j: 1 / 0, lambda d, j, m: seen.append(j["ref"]))
    assert seen == ["b"] and not jobs.work(db, "triage", clock, None, None)
