"""Which files may leave the repository and which of those a proposal may touch."""
import re

from tara.core.text import CONTROL, secrets_in

CODE = set("""js jsx mjs cjs ts tsx mts cts vue svelte astro py php phtml rb erb go rs java kt kts scala cs fs vb swift dart
    ex exs erl clj lua pl pm c h cc cpp hpp html htm twig ejs hbs pug liquid jsp asp aspx cshtml razor css scss sass less
    sql graphql gql sh bash ps1 json yml yaml toml xml ini md mdx rst txt properties proto""".split())
FOLDERS = set("""node_modules bower_components jspm_packages .git .hg .svn .next .nuxt
    .output .svelte-kit .vercel .netlify .cache .parcel-cache .turbo .gradle .terraform .serverless .aws .ssh .gnupg .kube
    __pycache__ .venv venv virtualenv site-packages .tox .mypy_cache .pytest_cache .idea .vs htmlcov""".split())
# These hold output or other people's code, except inside the site's own source: src/pages/vendor, app/Http/Controllers/Vendor.
OUTPUT = {"vendor", "build", "dist", "out", "target", "coverage"}
SOURCE = set("src pages routes views controllers components features".split())
EXTENSIONS = set("""pem key p8 p12 pfx jks keystore truststore crt cer der csr asc gpg pgp ppk kdbx kdb ovpn mobileprovision
    tfstate tfvars db db3 sqlite sqlite3 mdb accdb dump dmp bak backup rdb frm ibd csv tsv xls xlsx xlsm ods parquet avro
    zip tar gz tgz bz2 xz 7z rar zst jar war ear whl egg nupkg gem deb rpm apk ipa aab iso img dmg
    exe dll so dylib a o obj lib class pyc pyo pyd wasm bin dat pack idx swf node
    png jpg jpeg gif webp avif bmp ico icns tif tiff psd ai eps svgz mp3 mp4 m4a wav ogg flac avi mov mkv webm
    woff woff2 ttf otf eot pdf doc docx ppt pptx map log pickle pkl npy npz h5 onnx pt pth safetensors gguf""".split())
NAMES = set(""".npmrc .yarnrc .yarnrc.yml .pypirc .netrc _netrc .htpasswd .pgpass .my.cnf .dockercfg .dockerconfigjson
    .git-credentials .s3cfg .boto .envrc .flaskenv auth.json kubeconfig wp-config.php master.key localsettings.php""".split())
_VAULT = r"(?:.*[._-])?(?:credentials?|secrets?|service[._-]?accounts?)(?:[_-][\w-]*)?"
DATA = r"json|ya?ml|toml|ini|xml|txt|conf|cfg|properties|enc"
# A credentials.json holds values. A credentials.py usually holds code, and the content scan still checks it.
PRIVATE = re.compile(r"\.env.*|.*\.env|\.\w+_history|\.?vault[_-]?pass(?:word|wd)?(?:[_-]file)?(?:\.txt)?|(?:pass(?:words?|wd)?|tokens?|sandi)\.txt"
                     r"|env\.(?:local|prod|production|staging|development)|id_(?:rsa|dsa|ecdsa|ed25519)(?:[._-].*)?"
                     r"|.*\.tfstate(?:\..*)?|.*\.tfvars(?:\..*)?|" + _VAULT + r"(?:(?:\.[\w-]+)*\.(?:" + DATA + r"))?")
# Source code may live in a folder with such a name. Data files, and files without an extension, hold the values.
PRIVATE_PATH = re.compile(r"(?:.*/)?(?:\.?secrets?/(?:.*/)?(?:[^/.]+|[^/]*\.(?:" + DATA + r"))"
                          r"|\.docker/config\.json|\.m2/settings\.xml|\.config/gh/hosts\.yml)")
DUMP = re.compile(r"(?:.*[._-])?(?:dump|backup|export|snapshot)s?(?:[._-].*)?\.sql")
DUMPED = re.compile(r"(?im)^(?:--|#|/\*)[^\n]{0,80}\b(?:(?:sql|database|mysql|mariadb) dump\b|heidisql|adminer [\d.]+|navicat|tableplus)"
                    r"|^/\*!40101 SET\b|^COPY [^\n]{1,2000} FROM stdin\b")
# Here an unquoted word is a value. In source code it is a name.
CONFIG = {"", "yml", "yaml", "json", "properties", "ini", "toml", "conf", "cfg", "config", "txt", "env",
          "md", "mdx", "rst", "sh", "bash"}
BUILT = re.compile(r".*[.-](?:min|bundle|chunk)\.(?:js|mjs|cjs|css)")

# Files that decide what runs, what is installed or who approves. A reporter's words must not lead there.
CONTROL_FOLDERS = set(""".github .gitlab .circleci .buildkite .husky .githooks githooks .azure .azuredevops .woodpecker .devcontainer
    .gitea .forgejo .semaphore .teamcity .mvn
    .docker deploy deployment deployments k8s kubernetes helm charts terraform ansible .ebextensions .platform""".split())
CONTROL_NAMES = set("""codeowners jenkinsfile procfile makefile .travis.yml .gitlab-ci.yml .drone.yml appveyor.yml azure-pipelines.yml
    bitbucket-pipelines.yml cloudbuild.yaml cloudbuild.yml buildspec.yml railway.json railway.toml package.resolved importmap.json flake.nix nixpacks.toml vercel.json netlify.toml
    fly.toml render.yaml app.yaml app.json heroku.yml serverless.yml serverless.yaml skaffold.yaml .pre-commit-config.yaml
    package.json package-lock.json npm-shrinkwrap.json pnpm-lock.yaml pnpm-workspace.yaml bun.lockb deno.json deno.jsonc deno.lock lerna.json
    pyproject.toml setup.py setup.cfg pipfile environment.yml environment.yaml composer.json gemfile go.mod go.sum go.work
    .cirrus.yml containerfile caddyfile .htaccess web.config firebase.json amplify.yml kustomization.yml kustomization.yaml chart.yaml
    cloudformation.yml cloudformation.yaml lefthook.yml .lefthook.yml crontab pip.conf build.sbt gradle-wrapper.properties
    directory.build.props directory.build.targets nuget.config
    cargo.toml pom.xml build.gradle build.gradle.kts settings.gradle settings.gradle.kts gradle.properties packages.config
    directory.packages.props pubspec.yaml mix.exs podfile package.swift bower.json""".split())
CONTROL_FILES = re.compile(r"\.git.*|dockerfile.*|(?:jenkinsfile|procfile|containerfile|wrangler)\..*|.*\.versions\.toml|ecosystem\.config\.[cm]?js"
                           r"|(?:.*[._-])?nginx(?:[._-].*)?\.conf|supervisord?\.conf|(?:.*[._-])?(?:entrypoint|release)\.sh|deploy\.(?:php|py)"
                           r"|azure-pipelines[\w.-]*\.ya?ml|serverless(?:\.[\w-]+)?\.(?:ya?ml|json|[cm]?[jt]s)|sst\.config\.[cm]?[jt]s|samconfig\.(?:toml|ya?ml)"
                           r"|pulumi(?:\.[\w-]+)?\.ya?ml|\.goreleaser\.ya?ml|(?:.*[._-])?deploy(?:[._-][\w-]*)?\.(?:sh|ya?ml|rb|ps1)"
                           r"|.*\.dockerfile|(?:docker-)?compose.*\.ya?ml|(?:.*[._-])?(?:requirements|constraints).*\.(?:txt|in)"
                           r"|.*\.lock|.*\.lockfile|.*\.(?:tf|hcl|csproj|fsproj|vbproj|sln|gemspec|podspec)"
                           r"|(?:.*[._-])?(?:licen[cs]es?|copying|notices?)(?:-[\w.-]*)?(?:\.(?:md|txt|rst|html))?")
# Other files in folders with these names are often application code.
CONTROL_PATHS = re.compile(r"(?:.*/)?(?:requirements/[^/]*\.(?:txt|in)|ci/[^/]*\.(?:ya?ml|sh))")

# Lower-case words after names were split at capitals, so "userSession" and "user_session" look the same.
SENSITIVE_PATH = re.compile(r"\b(?:auth(?!ors?\b|ored)\w*|login|logout|signin|signup|sso|oauth\w*|passwords?|sandi|session|sessions|cookies?|csrf|jwt|tokens?"
                            r"|pay|payments?|bayar|pembayaran|checkout|billing|invoices?|refunds?|charges?|permissions?|polic(?:y|ies)|roles?|acl|guards?|izin"
                            r"|crypto|crypt|encrypt\w*|decrypt\w*|security)\b")
SENSITIVE_TEXT = re.compile(r"\b(?:authenticat\w*|authori[sz]\w*|unauthori[sz]ed|password|passwords|kata sandi|jwt|oauth\d?|csrf|session|sessions"
                            r"|payments?|bayar|pembayaran|refunds?|credit card|kartu kredit|stripe|midtrans|xendit|paypal|permissions?|hak akses"
                            r"|bcrypt|argon2\w*|scrypt|hmac|encrypt\w*|decrypt\w*|crypto|signature|cookies?|login|logout|sign ?in"
                            r"|(?:is|require|ensure|check|verify)\w* (?:admin|auth|logged|role|token)|user role|(?:access|auth|api|refresh|bearer) tokens?"
                            r"|local storage\b[^\n]{0,40}\btoken|otp|md5|sha1)\b")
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


def output(path):
    """Whether a folder name says that this file was generated or belongs to a dependency."""
    source = set()
    for folder in path.split("/")[:-1]:
        # Android writes its output to app/build.
        if folder in OUTPUT and not source & SOURCE and not ("app" in source and folder in ("vendor", "target", "coverage")):
            return True
        source.add(folder.lower())
    return False


def readable(path):
    if not normal(path) or output(path):
        return False
    *folders, name = path.lower().split("/")
    if any(folder in FOLDERS or PRIVATE.fullmatch(folder) and folder.startswith(".env") for folder in folders):
        return False
    return not (name in NAMES or extension(path) in EXTENSIONS or PRIVATE.fullmatch(name) or PRIVATE_PATH.fullmatch(path.lower())
                or DUMP.fullmatch(name) or BUILT.fullmatch(name))


def changeable(path):
    if not readable(path):
        return False
    *folders, name = path.lower().split("/")
    return not (any(folder in CONTROL_FOLDERS for folder in folders) or name in CONTROL_NAMES or CONTROL_FILES.fullmatch(name)
                or CONTROL_PATHS.fullmatch(path.lower())
                or folders[-1:] == ["hooks"] and "." not in name)


def _words(text):
    return re.sub(r"[_\-./]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)).lower()


def sensitive(path, text):
    """A reminder to look closer, so a false alarm is better than silence."""
    return bool(SENSITIVE_PATH.search(_words(path)) or SENSITIVE_TEXT.search(_words(text)))


def secrets(path, text):
    """Lines of this file that look like they contain a secret."""
    return secrets_in(text, code=extension(path) not in CONFIG)


def withheld(path, text):
    """Why this file must not be sent to a model: 'secret', 'dump', 'long' or None. The value itself is never returned."""
    if any(len(line) > LINE for line in text.split("\n")):
        return "long"       # Generated code. The secret scan also reads only the start of a very long line.
    if extension(path) == "sql" and DUMPED.search(text):
        return "dump"
    return "secret" if secrets(path, text) else None
