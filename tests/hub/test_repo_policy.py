import pytest

from tara.repo import policy

READABLE = """src/app.js server/api/orders/[id].post.ts app/Http/Controllers/OrderController.php shop/views.py templates/a.html README.md
    package.json .github/workflows/ci.yml Dockerfile db/migrations/001_init.sql src/credentials.py src/secretSanta.ts lib/tokens.ts
    with-space/dua.js src/secrets/rotate.py .docker/php/index.php src/vault_passthrough.py src/environment.ts src/env.js locale/id.json .eslintrc.json .gitignore src/builder/x.js
    app/Http/Controllers/Vendor/OrderController.php src/pages/vendor/index.tsx app/target/page.tsx src/features/build/BuildList.tsx app/coverage/page.tsx
    resources/views/vendor/mail/x.blade.php""".split()
HIDDEN = """.env .env.example .env.local .envrc config/.env.production prod.env env.local cert.pem a.KEY id_rsa id_ed25519.pub x.p12 .npmrc
    .netrc wp-config.php credentials credentials.json aws-credentials.yml client_secret_12.json secrets.prod.yaml config/secrets.yml
    service-account.json firebase-service_account-x.json terraform.tfstate prod.tfvars data/customers.csv dump.sql backup-2026.sql
    app.db app.sqlite3 x.zip x.tar.gz logo.png app.min.js main.bundle.js 2.chunk.css app.js.map node_modules/a/index.js dist/app.js
    packages/web/build/x.js vendor/autoload.php .next/server/app.js __pycache__/a.pyc .git/config sub/.git/hooks/pre-commit .ssh/config
    app/build/outputs/x.js app/dist/x.js public/build/assets/app.js public/vendor/x.js static/vendor/a.js wwwroot/dist/x.js target/classes/x.xml vendor/src/x.php
    .aws/credentials error.log .env-prod .env_prod .flaskenv .vault_pass vault_pass.txt passwords.txt token.txt secrets/prod.yaml
    app/secrets/db_password .secrets/kunci.json .docker/config.json .config/gh/hosts.yml .m2/settings.xml .bash_history""".split()
UNSAFE = ["", "/etc/passwd", "../x.js", "a/../x.js", "./x.js", "a//b.js", "a/", "a\\b.js", "C:/x.js", "a\nb.js", "a\0.js", "a\u202ejs.js",
          "a" * 301, "a /b.js", 'a".js', None, 3]
FIXED = """.github/workflows/ci.yml .gitlab-ci.yml Jenkinsfile Dockerfile web/Dockerfile.prod docker-compose.yml compose.prod.yaml
    package.json web/package.json package-lock.json yarn.lock pnpm-lock.yaml poetry.lock Cargo.lock requirements.txt requirements-dev.txt
    pyproject.toml setup.py composer.json Gemfile Gemfile.lock go.mod go.sum pom.xml App.csproj CODEOWNERS docs/CODEOWNERS .husky/pre-commit
    .githooks/pre-push hooks/post-receive LICENSE LICENCE.md COPYING .gitattributes railway.toml vercel.json Procfile Makefile infra/main.tf
    deploy/run.sh k8s/web.yaml requirements/base.txt requirements/prod.txt gradle/libs.versions.toml gradle/wrapper/gradle-wrapper.properties
    build.sbt Directory.Build.props pip.conf .gitea/workflows/ci.yml .forgejo/workflows/ci.yml .semaphore/semaphore.yml .cirrus.yml ci/build.yml
    Jenkinsfile.prod Procfile.dev deploy.sh scripts/deploy.sh docker-entrypoint.sh Containerfile Caddyfile nginx.conf .htaccess web.config
    ecosystem.config.js wrangler.toml firebase.json amplify.yml config/deploy.yml kustomization.yaml Chart.yaml cloudformation.yml lefthook.yml
    crontab dev-requirements.txt test-requirements.txt toko.podspec Package.resolved importmap.json flake.nix Pulumi.yaml Pulumi.prod.yaml samconfig.toml serverless.ts
    serverless.yml sst.config.ts supervisord.conf release.sh scripts/release.sh deploy.php deploy.py azure-pipelines-prod.yml .goreleaser.yml""".split()


def test_readable_files():
    assert [p for p in READABLE if not policy.readable(p)] == []
    assert [p for p in HIDDEN + UNSAFE if policy.readable(p)] == []


def test_changeable_files():
    assert [p for p in FIXED + HIDDEN + UNSAFE if policy.changeable(p)] == []
    allowed = """src/app.js src/hooks/useCart.ts src/Notice.tsx license/check.py tsconfig.json locale/id.json README.md
        src/requirements/list.ts ci/report.py src/deploy.ts src/entrypoint.js src/nginx.ts src/firebase.js src/chart.js
        src/serverless-functions.tsx docs/serverless.md src/release.ts src/deployment.py""".split()
    assert [p for p in allowed if not policy.changeable(p)] == []


@pytest.mark.parametrize("name,good", [("main", True), ("feature/a-1", True), ("rilis#2", True), ("--upload-pack=x", False), ("-x", False),
                                       ("a..b", False), ("a b", False), ("a:b", False), ("a^{}", False), ("@{-1}", False), ("x.lock", False),
                                       ("a//b", False), ("a/", False), ("", False), (None, False), ("a\n", False)])
def test_branch_names(name, good):
    assert policy.branch_name(name) is good


def test_sensitive_files():
    for path in ("src/auth/login.ts", "app/PaymentService.php", "lib/session_store.rb", "src/userPermissions.js", "src/bayar.js"):
        assert policy.sensitive(path, "x"), path
    for text in ("const ok = verifyPassword(x)", "import bcrypt", "res.setCookie('a')", "stripe.charges()", "check_permission(user)", "if (!req.cookies.token) return",
                 "if (!user.isAdmin) return next()", "app.use(verifyToken)", "user.role !== 'admin'", "login(user)", "$_COOKIE['uid']", "md5(pin)",
                 "localStorage.getItem('token')"):
        assert policy.sensitive("src/a.js", text), text
    for path, text in (("src/author.js", "authorName"), ("src/list.js", "return items.map(row => row.name)"), ("src/tokenizer.py", "x = 1"),
                       ("src/a.js", '<div role="button">'), ("src/map.js", "map.addPin(pin)"), ("src/a.js", "localStorage.getItem('theme')"),
                       ("src/a.css", "/* design tokens */")):
        assert not policy.sensitive(path, text), path


def test_a_file_name_is_not_a_key():
    for path in ("src/pages/sk-pengangkatan-pegawai.tsx", "assets/css/sk-spinner-wandering-cubes.css", "sk-pengangkatan-pegawai-2026.tsx", "docs/sk-dosen-tetap-tahun-2025.md"):
        assert policy.secrets("x.js", path) == [], path


def test_withheld_content():
    key = "gh" + "p_" + "a1B2" * 8
    assert policy.withheld("a.js", "const a = 1") is None
    assert policy.withheld("a.js", "const a = 1\nconst key = '" + key + "'") == "secret"
    assert policy.withheld("a.sh", "API_KEY=abcd1234efgh") == "secret"
    assert policy.withheld("a.js", "x" * 6000 + key) == "long"


VALUE = "kopi" + "Susu99Rahasia"


@pytest.mark.parametrize("path,text", [
    ("config/bayar.yml", f"password: {VALUE}"), ("docker-compose.yml", f"    MYSQL_ROOT_PASSWORD: {VALUE}"), ("compose.yaml", f"  - DB_PASSWORD={VALUE}"),
    ("src/application.properties", f"spring.datasource.password={VALUE}"), ("app.ini", f"password = {VALUE}"), ("Dockerfile", f"ENV DB_PASSWORD {VALUE}"), ("Dockerfile", f"ARG db_password={VALUE}"),
    ("README.md", f"Password: {VALUE}"), ("docs/setup.md", "DB password = kopiSusuRahasia"), ("scripts/run.sh", "password=kopiSusuRahasia"),
    ("scripts/run.sh", "export DB_PASSWORD=kopiSusuRahasia # x"), ("config/db.xml", f"<password>{VALUE}</password>"),
    ("appsettings.json", f'{{"Db": "Server=db;User Id=sa;Password={VALUE};"}}')])
def test_unquoted_values_in_settings_are_secrets(path, text):
    assert policy.withheld(path, "a: 1\n" + text) == "secret"


def test_names_in_code_and_settings_are_not_secrets():
    assert policy.withheld("src/a.py", "login(password=password)\ntoken = request.token") is None
    assert policy.withheld("ci.yml", "password: ${{ secrets.DB_PASSWORD }}\npassword: ${DB_PASSWORD}") is None
    assert policy.withheld("run.sh", 'PASSWORD="${1}"\npassword=$(cat x)\nread -p "Password: " pass\necho "$DB_PASSWORD"') is None
    assert policy.withheld("README.md", "Set `DB_PASSWORD` first.\nDB_PASSWORD=<your password>\nLupa password? Buka /reset") is None


@pytest.mark.parametrize("head", ["-- phpMyAdmin SQL Dump", "-- MySQL dump 10.13  Distrib 8.0.36", "/*!40101 SET NAMES utf8 */;", "-- MariaDB dump 10.19",
                                  "--\n-- PostgreSQL database dump\n--", "-- Adminer 4.8.1 MySQL 8.0.30 dump", "COPY public.users (id, email) FROM stdin;"])
def test_database_dumps_are_withheld(head):
    rows = "\nINSERT INTO users VALUES\n(1, 'Budi', 'budi@contoh.id');\n"
    assert policy.withheld("database/toko.sql", head + rows) == "dump"
    assert policy.withheld("db/seed.sql", "-- Data awal untuk pengembangan" + rows) is None
