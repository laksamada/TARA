import pytest

from tara.repo import policy

READABLE = """src/app.js server/api/orders/[id].post.ts app/Http/Controllers/OrderController.php shop/views.py templates/a.html README.md
    package.json .github/workflows/ci.yml Dockerfile db/migrations/001_init.sql src/credentials.py src/secretSanta.ts lib/tokens.ts
    with-space/dua.js src/environment.ts src/env.js locale/id.json .eslintrc.json .gitignore src/builder/x.js""".split()
HIDDEN = """.env .env.example .env.local .envrc config/.env.production prod.env env.local cert.pem a.KEY id_rsa id_ed25519.pub x.p12 .npmrc
    .netrc wp-config.php credentials credentials.json aws-credentials.yml client_secret_12.json secrets.prod.yaml config/secrets.yml
    service-account.json firebase-service_account-x.json terraform.tfstate prod.tfvars data/customers.csv dump.sql backup-2026.sql
    app.db app.sqlite3 x.zip x.tar.gz logo.png app.min.js main.bundle.js 2.chunk.css app.js.map node_modules/a/index.js dist/app.js
    packages/web/build/x.js vendor/autoload.php .next/server/app.js __pycache__/a.pyc .git/config sub/.git/hooks/pre-commit .ssh/config
    .aws/credentials error.log""".split()
UNSAFE = ["", "/etc/passwd", "../x.js", "a/../x.js", "./x.js", "a//b.js", "a/", "a\\b.js", "C:/x.js", "a\nb.js", "a\0.js", "a\u202ejs.js",
          "a" * 301, "a /b.js", 'a".js', None, 3]
FIXED = """.github/workflows/ci.yml .gitlab-ci.yml Jenkinsfile Dockerfile web/Dockerfile.prod docker-compose.yml compose.prod.yaml
    package.json web/package.json package-lock.json yarn.lock pnpm-lock.yaml poetry.lock Cargo.lock requirements.txt requirements-dev.txt
    pyproject.toml setup.py composer.json Gemfile Gemfile.lock go.mod go.sum pom.xml App.csproj CODEOWNERS docs/CODEOWNERS .husky/pre-commit
    .githooks/pre-push hooks/post-receive LICENSE LICENCE.md COPYING .gitattributes railway.toml vercel.json Procfile Makefile infra/main.tf
    deploy/run.sh k8s/web.yaml""".split()


def test_readable_files():
    assert [p for p in READABLE if not policy.readable(p)] == []
    assert [p for p in HIDDEN + UNSAFE if policy.readable(p)] == []


def test_changeable_files():
    assert [p for p in FIXED + HIDDEN + UNSAFE if policy.changeable(p)] == []
    allowed = "src/app.js src/hooks/useCart.ts src/Notice.tsx license/check.py tsconfig.json locale/id.json README.md".split()
    assert [p for p in allowed if not policy.changeable(p)] == []


@pytest.mark.parametrize("name,good", [("main", True), ("feature/a-1", True), ("rilis#2", True), ("--upload-pack=x", False), ("-x", False),
                                       ("a..b", False), ("a b", False), ("a:b", False), ("a^{}", False), ("@{-1}", False), ("x.lock", False),
                                       ("a//b", False), ("a/", False), ("", False), (None, False), ("a\n", False)])
def test_branch_names(name, good):
    assert policy.branch_name(name) is good


def test_sensitive_files():
    for path in ("src/auth/login.ts", "app/PaymentService.php", "lib/session_store.rb", "src/userPermissions.js", "src/bayar.js"):
        assert policy.sensitive(path, "x"), path
    for text in ("const ok = verifyPassword(x)", "import bcrypt", "res.setCookie('a')", "stripe.charges()", "check_permission(user)"):
        assert policy.sensitive("src/a.js", text), text
    for path, text in (("src/author.js", "authorName"), ("src/list.js", "return items.map(row => row.name)"), ("src/tokenizer.py", "x = 1")):
        assert not policy.sensitive(path, text), path


def test_withheld_content():
    key = "gh" + "p_" + "a1B2" * 8
    assert policy.withheld("const a = 1") is None
    assert policy.withheld("const a = 1\nconst key = '" + key + "'") == "secret"
    assert policy.withheld("API_KEY=abcd1234efgh") == "secret"
    assert policy.withheld("x" * 6000 + key) == "long"
