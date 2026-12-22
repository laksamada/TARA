"""Which files may leave the repository and which of those a proposal may touch."""
import re

from tara.core.text import CONTROL, secrets_in

CODE = set("""js jsx mjs cjs ts tsx mts cts vue svelte astro py php phtml rb erb go rs java kt kts scala cs fs vb swift dart
    ex exs erl clj lua pl pm c h cc cpp hpp html htm twig ejs hbs pug liquid jsp asp aspx cshtml razor css scss sass less
    sql graphql gql sh bash ps1 json yml yaml toml xml ini md mdx rst txt properties proto""".split())
FOLDERS = set("""node_modules bower_components jspm_packages vendor dist build out target coverage .git .hg .svn .next .nuxt
    .output .svelte-kit .vercel .netlify .cache .parcel-cache .turbo .gradle .terraform .serverless .aws .ssh .gnupg .kube
    __pycache__ .venv venv virtualenv site-packages .tox .mypy_cache .pytest_cache .idea .vs htmlcov""".split())
EXTENSIONS = set("""pem key p8 p12 pfx jks keystore truststore crt cer der csr asc gpg pgp ppk kdbx kdb ovpn mobileprovision
    tfstate tfvars db db3 sqlite sqlite3 mdb accdb dump dmp bak backup rdb frm ibd csv tsv xls xlsx xlsm ods parquet avro
    zip tar gz tgz bz2 xz 7z rar zst jar war ear whl egg nupkg gem deb rpm apk ipa aab iso img dmg
    exe dll so dylib a o obj lib class pyc pyo pyd wasm bin dat pack idx swf node
    png jpg jpeg gif webp avif bmp ico icns tif tiff psd ai eps svgz mp3 mp4 m4a wav ogg flac avi mov mkv webm
    woff woff2 ttf otf eot pdf doc docx ppt pptx map log pickle pkl npy npz h5 onnx pt pth safetensors gguf""".split())
NAMES = set(""".npmrc .yarnrc .yarnrc.yml .pypirc .netrc _netrc .htpasswd .pgpass .my.cnf .dockercfg .dockerconfigjson
    .git-credentials .s3cfg .boto .envrc auth.json kubeconfig wp-config.php master.key localsettings.php""".split())
_VAULT = r"(?:.*[._-])?(?:credentials?|secrets?|service[._-]?accounts?)(?:[_-][\w-]*)?"
# A credentials.json holds values. A credentials.py usually holds code, and the content scan still checks it.
PRIVATE = re.compile(r"\.env(?:\..*|rc)?|.*\.env|env\.(?:local|prod|production|staging|development)|id_(?:rsa|dsa|ecdsa|ed25519)(?:[._-].*)?"
                     r"|.*\.tfstate(?:\..*)?|.*\.tfvars(?:\..*)?|" + _VAULT + r"(?:(?:\.[\w-]+)*\.(?:json|ya?ml|toml|ini|xml|txt|conf|cfg|properties|enc))?")
DUMP = re.compile(r"(?:.*[._-])?(?:dump|backup|export|snapshot)s?(?:[._-].*)?\.sql")
BUILT = re.compile(r".*[.-](?:min|bundle|chunk)\.(?:js|mjs|cjs|css)")

# Files that decide what runs, what is installed or who approves. A reporter's words must not lead there.
CONTROL_FOLDERS = set(""".github .gitlab .circleci .buildkite .husky .githooks githooks .azure .azuredevops .woodpecker .devcontainer
    .docker deploy deployment deployments k8s kubernetes helm charts terraform ansible .ebextensions .platform""".split())
CONTROL_NAMES = set("""codeowners jenkinsfile procfile makefile .travis.yml .gitlab-ci.yml .drone.yml appveyor.yml azure-pipelines.yml
    bitbucket-pipelines.yml cloudbuild.yaml cloudbuild.yml buildspec.yml railway.json railway.toml nixpacks.toml vercel.json netlify.toml
    fly.toml render.yaml app.yaml app.json heroku.yml serverless.yml serverless.yaml skaffold.yaml .pre-commit-config.yaml
    package.json package-lock.json npm-shrinkwrap.json pnpm-lock.yaml pnpm-workspace.yaml bun.lockb deno.json deno.jsonc deno.lock lerna.json
    pyproject.toml setup.py setup.cfg pipfile environment.yml environment.yaml composer.json gemfile go.mod go.sum go.work
    cargo.toml pom.xml build.gradle build.gradle.kts settings.gradle settings.gradle.kts gradle.properties packages.config
    directory.packages.props pubspec.yaml mix.exs podfile package.swift bower.json""".split())
CONTROL_FILES = re.compile(r"\.git.*|dockerfile.*|.*\.dockerfile|(?:docker-)?compose.*\.ya?ml|(?:requirements|constraints).*\.(?:txt|in)"
                           r"|.*\.lock|.*\.lockfile|.*\.(?:tf|hcl|csproj|fsproj|vbproj|sln|gemspec)"
                           r"|(?:.*[._-])?(?:licen[cs]es?|copying|notices?)(?:-[\w.-]*)?(?:\.(?:md|txt|rst|html))?")

# Lower-case words after names were split at capitals, so "userSession" and "user_session" look the same.
SENSITIVE_PATH = re.compile(r"\b(?:auth(?!ors?\b|ored)\w*|login|logout|signin|signup|sso|oauth\w*|passwords?|sandi|session|sessions|cookies?|csrf|jwt|tokens?"
                            r"|pay|payments?|bayar|pembayaran|checkout|billing|invoices?|refunds?|charges?|permissions?|polic(?:y|ies)|roles?|acl|guards?|izin"
                            r"|crypto|crypt|encrypt\w*|decrypt\w*|security)\b")
SENSITIVE_TEXT = re.compile(r"\b(?:authenticat\w*|authori[sz]\w*|unauthori[sz]ed|password|passwords|kata sandi|jwt|oauth\d?|csrf|session|sessions"
                            r"|payments?|bayar|pembayaran|refunds?|credit card|kartu kredit|stripe|midtrans|xendit|paypal|permissions?|hak akses"
                            r"|bcrypt|argon2\w*|scrypt|hmac|encrypt\w*|decrypt\w*|crypto|signature|set cookie)\b")
LINE = 5000


def branch_name(value):
    """Plain names only. Anything Git could read as an option or an expression is refused."""
    return bool(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./+#-]{0,199}", value) and ".." not in value
                and "//" not in value and not value.endswith(("/", ".", ".lock")))


def normal(path):
    """Relative, inside the repository and written in exactly one way."""
    return bool(isinstance(path, str) and 0 < len(path) <= 300 and not CONTROL.search(path)
                and not re.search(r'[\\:"\n\r\t]', path) and all(p not in ("", ".", "..") and p == p.strip() for p in path.split("/")))


def extension(path):
    name = path.rsplit("/", 1)[-1].lower()
    return name.rsplit(".", 1)[1] if "." in name[1:] else ""


def readable(path):
    if not normal(path):
        return False
    *folders, name = path.lower().split("/")
    if any(folder in FOLDERS or PRIVATE.fullmatch(folder) and folder.startswith(".env") for folder in folders):
        return False
    return not (name in NAMES or extension(path) in EXTENSIONS or PRIVATE.fullmatch(name) or DUMP.fullmatch(name) or BUILT.fullmatch(name))


def changeable(path):
    if not readable(path):
        return False
    *folders, name = path.lower().split("/")
    return not (any(folder in CONTROL_FOLDERS for folder in folders) or name in CONTROL_NAMES or CONTROL_FILES.fullmatch(name)
                or folders[-1:] == ["hooks"] and "." not in name)


def _words(text):
    return re.sub(r"[_\-./]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)).lower()


def sensitive(path, text):
    """A reminder to look closer, so a false alarm is better than silence."""
    return bool(SENSITIVE_PATH.search(_words(path)) or SENSITIVE_TEXT.search(_words(text)))


def withheld(text):
    """Why this file must not be sent to a model: 'secret', 'long' or None. The value itself is never returned."""
    if any(len(line) > LINE for line in text.split("\n")):
        return "long"       # Generated code. The secret scan also reads only the start of a very long line.
    return "secret" if secrets_in(text) else None
