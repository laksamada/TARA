import subprocess
import sys
import time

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


# (report, the part that nobody may read)
PRIVATE = [
    ("hp:081234567890 NIK:3174012345678901 tidak bisa bayar", "0812"), ("hp:081234567890 NIK:3174012345678901 tidak bisa bayar", "3174"),
    ("WA:0812-3456-7890 tidak dibalas", "3456"), ("kartu:4111111111111111 ditolak terus", "4111"), ("rekening BCA:1234567890 belum masuk", "12345"),
    ("081234567890: tidak bisa login", "0812"), ("081234567890/081298765432 dua-duanya gagal", "08129"), ("chat ke wa.me/6281234567890 ya", "6281"),
    ("hp081234567890 tidak dapat OTP", "0812"), ("nomor 0812/3456/7890 dibilang salah", "3456"), ("kode tidak sampai ke +62 812\u20113456\u20117890", "3456"),
    ("kode tidak sampai ke +62 812\u20133456\u20137890", "3456"), ("hubungi no.081234567890", "0812"), ("081234567890-tolong dicek", "0812"),
    ("+62 (812) 3456-7890 tidak dapat kode", "3456"), ("0812 3456 7890 3 kali gagal", "7890"), ("telepon 021-5551234 tidak aktif", "555"),
    ("no.rek.1234567890 tidak terdaftar", "12345"), ("1234567890/BCA tidak bisa dipilih", "12345"), ("NIK3174012345678901 tidak dikenal", "3174"),
    ("NPWP 12.345.678.9-012.000 ditolak", "345"), ("23-12-2026 081234567890 gagal daftar", "0812"), ("sudah transfer Rp 150.000 dari 081234567890", "0812"),
    ("150.000.000 0812 3456 7890 tidak masuk", "3456"), ("nomor 62.812.345.678 tidak bisa dipakai", "812"), ("0 8 1 2 3 4 5 6 7 8 9 0 itu nomorku", "8 9 0"),
    ("email budi@contoh.id tidak dapat balasan", "budi"), ("buka https://toko.id/a?b=1 malah kosong", "toko.id"),
    ("password: kopi99 tidak bisa dipakai", "kopi99"), ("password adalah kucing", "kucing"), ("password is kucing", "kucing"),
    ("password itu kopi99 tapi ditolak", "kopi99"), ("sandinya kopi99 ditolak", "kopi99"), ("PIN: 123456 dibilang salah", "123456"),
    ("otp 771204 dibilang salah", "771204"), ("password: salah99", "salah99"), ("password: tidakbisa", "tidakbisa"), ("kata sandi: bisa.gila9", "gila9"),
    ("pass: kopi99 tidak diterima", "kopi99"), ("rekening 1234567890: saldo tidak muncul", "12345"),
    ("rekening 123.456.789 belum masuk", "456"), ("rekening 123.456.789.012 belum masuk", "456"), ("nomor kartu 5.123.456.789.012 ditolak", "456"),
    ("nomor WA 628.123.456.789 tidak aktif", "456"), ("628.123.456.789 tidak aktif", "456"), ("No. Rek: BCA 123.456.789 belum masuk", "456"),
    ("rekening saya 123.456.000 belum masuk", "456"), ("saldo rekening 123.456.789 tidak muncul", "456"),
    ("cvv 123 hari ini ditolak", "123"), ("CVV: 123 kali ini ditolak", "123"), ("pin 456 jam 10 tadi ditolak", "456"), ("cvv kartu saya 123 hari Senin ditolak", "123"),
    ("cvc 123, ditolak terus", "123"), ("password 123 hari ini ditolak", "123"),
    ("kode verifikasi: 771204 ditolak", "771204"), ("PIN ATM saya 123456", "123456"), ("OTP yang masuk 771204", "771204"), ("OTP yang dikirim adalah 771204", "771204"),
    ("kode OTP 771 204", "771"), ("kode OTP 771 204", "204"), ("OTP: 771 204", "204"), ("pin 771 204", "204"), ("verification code 771204", "771204"), ("my code is 771204", "771204"),
    ("password akun budi kopi99", "kopi99"), ("password lama kopi99 password baru teh88", "kopi99"), ("password lama kopi99 password baru teh88", "teh88"),
    ("password yang saya pakai kopi99", "kopi99"), ("pwd kopi99 ditolak", "kopi99"), ("pass saya kopi99", "kopi99"), ("pasword saya kopi99", "kopi99"), ("paswod: kopi99", "kopi99"),
    ("password 'kucinggarong' ditolak", "kucing"), ("kata kunci saya kopi99", "kopi99"), ("token saya ab12cd34ef56", "ab12"), ("api key saya ab12cd34ef56", "ab12"),
    ("session=ab12cd34ef56ab78", "ab12"), ("password: 100%Rahasia", "Rahasia"), ("password baru saya: kucing", "kucing"),
    ("pesanan 1234567890 081234567890 hilang", "0812"), ("pesanan nomor 081234567890", "0812"), ("transaksi rekening 1234567890", "12345"), ("pesanan 4111111111111111", "4111"),
    ("nomor 1234567890 di pesanan", "12345"), ("isi file: DB_PASSWORD: str = 'kopi99x'", "kopi99"), ("isi file:\nENV DB_PASSWORD kopi99x", "kopi99"),
    ("buka https://ani:kopi99@toko.id/undangan/melati?a=b gagal", "undangan"), ("buka https://toko.id/reset?token=ab12cd34;kode=melati gagal", "melati"),
    ("0812 - 3456 - 7890 tidak dapat kode", "3456"), ("0812 \u2013 3456 \u2013 7890 tidak dapat kode", "3456"), ("+62 812 - 3456 - 7890 tidak dapat kode", "3456"), ("+62 - 812 - 3456 - 7890 tidak dapat kode", "3456"),
]
PLAIN = [
    "total Rp 150.000.000 tidak muncul", "Rp150.000.000 hilang dari laporan", "Rp. 1.250.000,00 jadi salah", "IDR 150000000 belum masuk",
    "harga 100.000.000 berubah jadi 0", "150000000 rupiah hilang", "harga 50.000 100.000 tertukar", "saring 150.000-200.000 hasilnya kosong",
    "23-12-2026 14.30 gagal bayar", "23/12/2026 14:30:15 gagal bayar", "08-12-2026 14.30 gagal bayar", "08/12/2026 14:30 gagal bayar",
    "08/12/26 14.30 gagal bayar", "2026-12-23 14:30 gagal bayar", "2026-12-23T14:30:00.123Z gagal bayar", "01-12-2026 - 31-12-2026 laporannya kosong",
    "08-12-2026 14.30 2 kali gagal", "150.000.000 2 kali muncul", "IP 192.168.100.200 ditolak", "IP 192.168.1.10:8080 ditolak",
    "Chrome 143.0.7499.41 layarnya putih", "app.js:120:4567", "at pay (/src/checkout.js:5:55)", "faktur INV/2026/08/0001234 kosong",
    "pesanan INV-2026122300012345 hilang", "resi JP1234567890 tidak ditemukan", "Tidak bisa login, password itu selalu ditolak",
    "PIN is not accepted", "password: tidak bisa diganti", "ValidationError: password is required", "token is invalid", "Token is expired",
    "password adalah wajib", "password 100% benar", "password: must be at least 8 characters", "password: This field is required.",
    "kata sandi: salah.", "password 8-12 karakter ditolak", "otp 120 detik belum masuk", "token: undefined", "password itu yang salah",
    "Unexpected token < in JSON at position 0", "jam 08.15-10.30 tidak bisa dibuka", "mode bypass: aktif",
    "saldo rekening 150.000.000 tidak muncul", "transfer 628.000.000 gagal", "harga 62.850.000 salah", "saring harga 0 - 85000000 hasilnya kosong", "stok kartu 150.000 tidak berubah",
    "nomor pesanan salah, total 123.456.789", "pin 120 detik kedaluwarsa", "cvv 3 digit ditolak", "pin 3 kali salah", "password 100 kali dicoba gagal",
    "token listrik 50000 belum masuk", "pass masuk 404 muncul", "otp masuk 10.30 tapi gagal", "otp baru masuk 5 menit kemudian", "kata kunci iphone13 tidak ketemu",
    "halaman sk-pengangkatan-pegawai error", "buka sk-dosen-tetap-tahun-2025 gagal", "SyntaxError: Unexpected token: string", "Unexpected token abc in JSON",
    "Access denied for user 'root'@'localhost' (using password: YES)", "password: Expected string, received undefined", "Password: tombol mata tidak berfungsi",
    "OTP: halaman putih", "PIN: kolom tidak muncul", "my password is rejected", "pin is locked", "OTP is delayed 5 minutes", "password baru minimal 8 karakter",
    "pesanan nomor 2026122300012 hilang", "invoice 00012345678 kosong", "resi 0012345678901 tidak ada", "No. pesanan 1234567890 hilang", "ID transaksi 9876543210 gagal",
    "Muncul tulisan password: salah! padahal sudah benar", "password: salah?", "password: kosong!", "password: wajib!", "password: gagal!!", "password: invalid!",
    "password: 8-12 karakter", "password: 100%", "kata sandi: salah!", 'tulisan password "salah" muncul',
    "08 - 12 - 2026 14.30 gagal bayar", "01 / 08 / 2026 10.30 gagal bayar", "jam 08.15 - 10.30 120 orang gagal", "jam 08.00-17.00 150 pesanan hilang",
]


def test_private_details_never_stay():
    assert len(PRIVATE) >= 30 and len(PLAIN) >= 30
    left = [(text, mask(tidy(text))) for text, value in PRIVATE if value in mask(tidy(text))[0] or not mask(tidy(text))[1]]
    assert left == []


def test_evidence_stays_readable():
    assert [(text, mask(tidy(text))[0]) for text in PLAIN if mask(tidy(text)) != (text, [])] == []


def test_a_masked_report_is_never_held_back():
    """The scan before a model call must accept what masking let through, or one report blocks its whole problem."""
    texts = [text for text, _ in PRIVATE] + PLAIN + CODE_WITH_SECRETS
    assert [text for text in texts if any(secrets_in(mask(tidy(text))[0], code=code) for code in (True, False))] == []
    assert [text for text in texts if mask(mask(tidy(text))[0]) != (mask(tidy(text))[0], [])] == []


@pytest.mark.parametrize("part", ["0", "0 ", "08", "1.234.", "1.000-", "12-12-", "62 8", "1.1.1.", "Rp 1.000", "password ", "password:", "password nya",
                                  "password itu ", "0812 - ", "08 - ", "08.15 - ", "nomor 123.456.789 ", "rekening saya ", "cvv ", "pin 1", "cvv kartu", "<password>", "<password ",
                                  'name="password" ', "<a", "ENV PASSWORD ", "ENV A", "pass", '"a=b;', "a=;", "new PDO(a,", "new PDO('a','", "define('PASSWORD','", "(a)", "'", "-", "(", " ",
                                  "password: string ", "password: a|", "password:\n ", "env('password',", "name: password\n", "a:b@", "redis://:", "identified with a ", "password akun a ", "otp nya",
                                  "token saya ", "sk-", "sk-a-", "password||", "password=\"a ", "password=\"/a/", "password='a:1|", "pass saya ", "pesanan 1", "reset/", "base64:", "1234567890:", "Mid-server-", "a@", "A1", "eyJ", "a://"])
def test_hostile_text_is_scanned_quickly(part):
    text = (part * 20000)[:20000]
    start = time.perf_counter()
    mask(text), secrets_in(text), secrets_in(text, code=False)
    assert time.perf_counter() - start < 1


LITERAL = "kopi" + "Susu99Rahasia"


@pytest.mark.parametrize("text", [
    f"define('DB_PASSWORD', '{LITERAL}');", f"define( \"DB_PASS\", \"{LITERAL}\" );", f"mysqli_connect('localhost','toko','{LITERAL}','toko');",
    f"$db = new mysqli($host, $user, '{LITERAL}', $name);", f"$pdo = new \\PDO('mysql:host=localhost;dbname=toko', 'toko', '{LITERAL}');",
    f"$pdo = new PDO(getenv('DSN'), getenv('DB_USER'), \"{LITERAL}\");", f"$pass = '{LITERAL}';", f"auth: {{ user: 'toko', pass: '{LITERAL}' }}",
    f"$dbPass = '{LITERAL}';", f'"Server=db;User Id=sa;Password={LITERAL};"', f"\\Midtrans\\Config::$serverKey = '{LITERAL}';",
    f"encryption_key: '{LITERAL}'", "$key = 'Mid-server-" + "aB3d" * 6 + "';", "xnd_production_" + "aB3d" * 10, f"<password>{LITERAL}</password>",
    f"<db:userPassword encrypted='false'>{LITERAL}</db:userPassword>", f'<property name="password" value="{LITERAL}"/>', f'<add key="Shop.ApiKey" value="{LITERAL}" />',
    f"ENV DB_PASSWORD {LITERAL}", "'base64:" + "a" * 43 + "='",
    "bot('123456789:" + "aB3dE" * 7 + "')"])
def test_secrets_of_common_sites_are_found(text):
    assert secrets_in("<?php\n" + text) == [2]


LETTERS = "aB3d"
CODE_WITH_SECRETS = [
    f"PASSWORD: str = '{LITERAL}'", "PASSWORD: str = 'rahasiasekali'", f"const dbPassword: string = '{LITERAL}'", f"private apiKey: string = '{LITERAL}'",
    f"os.getenv('DB_PASSWORD', '{LITERAL}')", f"os.environ.get('SECRET_KEY', '{LITERAL}')", f'SECRET_KEY = config("SECRET_KEY", default="{LITERAL}")',
    f"const jwtSecret = process.env.JWT_SECRET || '{LITERAL}'", "const jwtSecret = process.env.JWT_SECRET || 'supersecret'", f"process.env['JWT_SECRET'] ?? \"{LITERAL}\";",
    f"'password' => env('DB_PASSWORD', '{LITERAL}'),", f"$p = getenv('DB_PASS') ?: '{LITERAL}';",
    f"MYSQL_PASSWORD: ${{DB_PASSWORD:-{LITERAL}}}", f"spring.datasource.password=${{DB_PASSWORD:{LITERAL}}}", f"const p = user.password || '{LITERAL}'",
    f"pymysql.connect('localhost','root','{LITERAL}')", f'MySQLdb.connect("localhost", "root", "{LITERAL}", "toko")', f'DriverManager.getConnection(url, "root", "{LITERAL}")',
    f'sql.Open("mysql", "root:{LITERAL}@tcp(localhost:3306)/toko")', f"redis://:{LITERAL}@cache:6379", f"CREATE USER 'toko'@'%' IDENTIFIED BY '{LITERAL}';", f"create user 'toko' identified by '{LITERAL}';",
    f"password = b'{LITERAL}'", f"password = r'{LITERAL}'", f"define('AUTH_KEY', 'x@ Y9|{LITERAL} ,z');", f'var apiKey string = "{LITERAL}"', f'char password[] = "{LITERAL}";',
    "hf_" + LETTERS * 8, "gsk_" + LETTERS * 12, "whsec_" + LETTERS * 8, "shpat_" + "ab3d" * 8, "GOCSPX-" + LETTERS * 7, "dop_v1_" + "ab3d" * 16,
    "https://discord.com/api/webhooks/123456789012345678/" + LETTERS * 17, "sk-proj-" + LETTERS * 8, "sk-or-v1-" + "ab3d" * 16, "sk-ant-api03-" + LETTERS * 8,
    # Near misses of the harmless texts below.
    'password = "passwordadmin"', 'password = "rahasiasandi"', 'password = "abcd efgh ijkl mnop"', '"api_key": "first second1"', 'credentials: "included99"',
    'secret = "/x8Kp2mQz9aLwB4cD="', "adminPassword = 123456", "// password: kopi-susu99"]


@pytest.mark.parametrize("text", CODE_WITH_SECRETS)
def test_secrets_behind_a_type_or_a_lookup_are_found(text):
    assert secrets_in("x = 1\n" + text) == [2]


@pytest.mark.parametrize("text,line,code", [
    (f"const dbPassword =\n    '{LITERAL}'", 2, True), (f'os.environ.get(\n  "DB_PASSWORD",\n  "{LITERAL}"\n)', 3, True), (f"password:\n  {LITERAL}", 2, False),
    (f"- name: DB_PASSWORD\n  value: {LITERAL}", 2, False), (f'{{"name": "DB_PASSWORD", "value": "{LITERAL}"}}', 1, False),
    ("password:\n  minLength: 8", None, False), ("- name: DB_PASSWORD\n  valueFrom:\n    secretKeyRef:\n      name: db", None, False),
    ("REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0", None, False), ("password: Kata sandi", None, False)])
def test_values_on_the_next_line_and_in_settings(text, line, code):
    assert secrets_in(text, code=code) == ([line] if line else [])


@pytest.mark.parametrize("text", [
    "fetch(url, {credentials: 'include'})", 'credentials: "same-origin",', 'type C = { credentials?: "same-origin" | "include" | "omit" }',
    'const [password, setPassword] = useState<string>("")', "const [secret, setSecret] = useState<string | null>(null)", "showPassword = !showPassword",
    "if (password===confirmPassword) {", 'forgotPassword: "/lupa-sandi"', "resetPassword: '/api/v1/auth/reset-password/:token'", "const passwordRegex = /^.{8,}$/",
    'PASSWORD_HINT = "Minimal 10 karakter. Pakai kalimat yang mudah diingat."', '"password": "Kata sandi"', "password: 'Kata sandi minimal {min} karakter'", 'password: "Password"',
    "'password' => 'hashed',", "'password' => Hash::make($data['password']),", "'password' => \\Hash::make($p),", "'password' => 'Kata sandi salah.',", "'passwords' => 'users',",
    "'password' => 'required|min:8|confirmed',", "'password_timeout' => 10800,", "config('auth.password_timeout', '10800')", "'password' => env('DB_PASSWORD', ''),",
    "'passwords' => env('AUTH_PASSWORD_BROKER', 'users'),", "'table' => env('AUTH_PASSWORD_RESET_TOKEN_TABLE', 'password_reset_tokens'),",
    '$sql = "UPDATE users SET password=:password WHERE id=:id";', ".password:hover{", ".password:focus-visible {", "input.password:not(.x) {", ".password::before{",
    "errors.password || 'Wajib'", "errors.password || 'Wajib diisi!'", "t.password ?? 'Password'", "passwordLabel: string = 'Password'", "password: Optional[str] = None",
    "define('AUTH_KEY', 'put your unique phrase here');", 'dsn = "root:%s@tcp(localhost)" % p', "// password: minimal 8 karakter",
    '<input type="password" name="password" :password="x" />', 'autoComplete={register ? "new-password" : "current-password"}', '"password": "パスワード"',
    '"pass": "List item has a <ul>, <ol> or role=\\"list\\" parent element"', "// https://user:pass@host/path", "# Load a library identified by 'name'.",
    "MYSQL_PASSWORD: ${DB_PASSWORD}", "MYSQL_PASSWORD: ${DB_PASSWORD:-}", "MYSQL_PASSWORD: ${DB_PASSWORD:?wajib}"])
def test_ordinary_login_code_is_not_withheld(text):
    assert secrets_in(text) == []


def test_a_connection_over_several_lines_is_found():
    assert secrets_in(f"$pdo = new PDO(\n  'mysql:host=localhost',\n  'toko',\n  '{LITERAL}'\n);") == [4]


@pytest.mark.parametrize("text", [
    "protected $fillable = ['name', 'email', 'password', 'phone'];", "protected $hidden = ['password', 'remember_token'];",
    "$request->only('password', 'email')", "mysqli_connect('localhost', 'root', '');", "new PDO($dsn, $user, $pass);", 'new mysqli($h, $u, "$pass");',
    "define('DB_PASSWORD', getenv('DB_PASSWORD'));", "define('ERR_PASSWORD', 'Kata sandi salah');", "let user='a';password=next;",
    'dsn = f"host={h};user={u};password={p}"', "If you use a client, pass :data:`h11.CLIENT`", "const bypass = 'aktif'",
    "<password>${env.DB_PASSWORD}</password>", '<property name="password" value="${db.password}"/>', '<input name="password" value="">', "<Password>Kata sandi salah</Password>",
    "ENV DB_PASSWORD_FILE /run/secrets/db", "ENV DB_PASSWORD $DB_PASSWORD", "<input type='password' name='password' />"])
def test_names_of_secrets_are_not_secrets(text):
    assert secrets_in(text) == []


def test_hidden_characters_are_removed():
    assert tidy("a\u200bb\u202e c\r\n\r\n\r\n\r\nd  e") == "ab c\n\nd e"


@pytest.mark.parametrize("mark", "\u061c \u17b4 \u180b \u2065 \u206a \u2800 \ufe00 \ufff9 \x9b \U000e0165".split(" "))
def test_every_invisible_character_is_removed(mark):
    assert tidy(f"a{mark}b") == "ab" and tidy("❤\ufe0f") == "❤\ufe0f"


def test_paths_lose_identifiers():
    assert clean_path("/users/budi@x.id/orders/8812?token=1#a") == "/users/:id/orders/:id"
    assert clean_path("/reset/9f8e7d6c5b4a39281716") == "/reset/:id"
    assert clean_path("/api/v1/checkout") == "/api/v1/checkout"
    for path in ("/reset-password/x7Kp2mQz9aLw", "/undangan/x7Kp2mQz9aLwB4cD", "/magic/Zk8sQ1vN3xR7", "/Reset/token=x7Kp2mQz9", "/reset/a;token=abcd"):
        assert clean_path(path) == "/" + path.split("/")[1] + "/:id"
    for path in ("/assets/checkout-BxK2f9.js", "/assets/index-D4f8KzQ1.js", "/src/reset/Login2FA.tsx", "/app/OrderV2Controller.php", "/produk/iPhone15Pro", "/reset/berhasil",
                 "/verify/email"):
        assert clean_path(path) == path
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


def link(d, key, **extra):
    return flow.to_problem(d, extra.pop("now", 2), d.execute("SELECT * FROM tickets WHERE id=?", (key,)).fetchone(),
                           title="T", **extra)


def problem(d, key):
    return d.execute("SELECT * FROM problems WHERE id=?", (key,)).fetchone()


def test_a_report_from_before_the_release_is_not_a_regression(db):
    for key in ("a", "old", "new"):
        ticket(db, key)
    with db.write() as d:
        d.execute("UPDATE tickets SET created=9 WHERE id='new'")
        pb = link(d, "a", signature="S")
        flow.release(d, 5, problem(d, pb), "Ani")
        assert link(d, "old", now=8, signature="S") == pb
    assert (row(db, "problems", pb)["status"], row(db, "problems", pb)["regressions"]) == ("released", 0)
    assert [row(db, "tickets", key)["status"] for key in ("a", "old")] == ["released"] * 2
    # Staff say that the fix failed for a report that was already linked, or a new report arrives.
    with db.write() as d:
        link(d, "old", now=10, problem_id=pb)
    assert (row(db, "problems", pb)["status"], row(db, "problems", pb)["regressions"]) == ("open", 1)
    with db.write() as d:
        flow.release(d, 11, problem(d, pb), "Ani")
        d.execute("UPDATE tickets SET created=12 WHERE id='new'")
        link(d, "new", now=12, signature="S")
    assert row(db, "problems", pb)["regressions"] == 2


def test_a_regression_reaches_silent_reporters_and_retires_the_patch(db):
    for key in ("a", "b"):
        ticket(db, key)
    with db.write() as d:
        pb = link(d, "a", signature="S")
        link(d, "b", signature="S")
        d.execute("""INSERT INTO proposals(id,org_id,project_id,problem_id,job_id,state,summary,reason,confidence,base_commit,branch,
            diff,diff_hash,blobs,files,citations,tests,files_read,model,processor,created,decided_by,decided)
            VALUES('PR','o','p',?,'j','approved','','','low','','','','','','','','','','','',1,'Ani',1)""", (pb,))
        flow.release(d, 3, problem(d, pb), "Ani")
        flow.expire(d, 3 + flow.WAIT)
        flow.confirm(d, 4 + flow.WAIT, d.execute("SELECT * FROM tickets WHERE id='b'").fetchone(), False)
    assert [row(db, "tickets", key)["status"] for key in ("a", "b")] == ["code", "code"]
    patch = row(db, "proposals", "PR")
    assert (patch["state"], patch["decided_by"]) == ("stale", "Ani")
    with db.write() as d:
        flow.release(d, 5 + flow.WAIT, problem(d, pb), "Ani")
    assert row(db, "tickets", "a")["status"] == "released"


def test_a_merge_takes_the_signature_along(db):
    for key in ("a", "b", "c", "d"):
        ticket(db, key)
    with db.write() as d:
        for key in ("a", "c", "d"):
            d.execute("INSERT INTO signals VALUES(?,'/','{}','S')", (key,))
        first, second = link(d, "a", signature="S"), link(d, "b")
        link(d, "a", problem_id=second)
        assert link(d, "c", signature="S") == second != first
        flow.release(d, 3, problem(d, second), "Ani")
        d.execute("UPDATE tickets SET created=4 WHERE id='d'")
        link(d, "d", now=4, signature="S")
    assert row(db, "problems", second)["regressions"] == 1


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
