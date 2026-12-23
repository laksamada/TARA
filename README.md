# Tara

Tara collects problem reports from the visitors of your websites and helps your team find the cause.

One owner connects any number of sites. Each site gets one script tag, which adds a report button. A report becomes a ticket for your staff. When a report points to a fault in the code, Tara can read a connected repository and propose a change. A developer reviews that change, approves or rejects it, and applies it in the usual way.

The interface is in Indonesian. Code and documentation are in English.

## What happens to a report

1. A visitor presses the button and describes the problem. The form also sends the page's address and title, the browser type, window size and language, the app version if the site sets one, and the script errors and failed requests of that page since Tara's script started. If the site passes the identity of a signed-in visitor to Tara, that is sent too. It does not collect request contents, headers, cookies, storage, page text or anything typed into the site.
2. The visitor receives a link that shows the status and any reply. No account is needed.
3. Tara masks email addresses, links, long numbers and secrets in the text. With a model switched on, it sorts the report: answered by one of your notes, needs a person, or probably a code fault. Without a model, every report goes straight to staff.
4. For a code fault, a developer presses **Cari penyebab di kode**. Tara reads one commit of the connected repository and returns a proposed diff with the lines it relied on, or a handoff that lists what it checked.
5. A developer approves or rejects the diff. Approval makes a patch file available for download.
6. After your own release, a developer marks the problem as released. Reporters are asked whether it works now. If one of them says no, the problem opens again.

## What Tara does not do

- It never writes to a repository. It does not commit, open pull requests or deploy.
- It does not run your code or your tests. A proposal has passed format checks only, so review and test it like any other change.
- It does not treat an approval or a download as a fix. A problem counts as solved only after a reporter confirms it, or after staff record a successful check.
- It sends no email. Invitations and password resets are links that you pass on yourself. New tickets can be announced in one Slack or Discord channel per site.
- It runs as one server process with one SQLite file. There is no support for several instances.

## Try it on your computer

You need Windows, [Git](https://git-scm.com), [Python 3.12](https://python.org) and [Node.js 24](https://nodejs.org). From the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File kit\start.ps1
```

The first start installs packages and builds the pages, so it needs the internet. Later starts do not. The kit then runs these addresses until you press Ctrl+C:

| Address | What it is |
| --- | --- |
| `http://localhost:8080` | Tara for staff. The test panel is at `http://localhost:8080/#/uji` |
| `http://127.0.0.1:8080` | Report forms and status pages |
| `http://127.0.0.1:5101` | A small shop with a fault in its shipping costs, not connected yet |
| `http://127.0.0.1:5102` | A leave request site with the tag and repository already in place. Tara shows it as installed after you open its report form once |
| `http://127.0.0.1:5103` | A copy of the shop at an address that Tara does not know |

The accounts and their generated passwords are in `var\kit\accounts.txt`. The test panel leads you from pasting the tag to installing a fix. The kit uses prepared answers instead of a model and labels them. It needs no keys and does not read your `.env`. Add `-Reset` to delete the kit's data and start over.

The script only prepares the tools and then runs [kit/run.py](kit/run.py). On Linux or macOS, install `requirements.txt` in a virtual environment, build `hub` and `widget` as shown under [Run it without Docker](#run-it-without-docker), and run `python kit/run.py`.

## Connect a site

Add the site and its address in Tara. Tara shows the tag for that site. It looks like this:

```html
<script src="https://report.example.com/widget/v1.js" data-site="pk_YOUR_SITE_KEY" crossorigin async></script>
```

Paste it on every page, just before `</body>`. For Next.js and other frameworks, use the snippet on the site's **Pemasangan** page: a framework that renders the whole document can remove a plain tag. The key is not a secret. The form opens only on the addresses you listed for the site. If the site has a Content Security Policy, allow the report address in `script-src` and `frame-src`.

The tag loads without holding up the page. That has two consequences:

- Script errors and failed requests from before Tara's script has loaded are not in the report. The **Pemasangan** page has an optional snippet for the start of `<head>` that keeps them.
- If the Tara server accepts connections but never answers, the browser delays the page's `load` event until the connection ends. This matters only for a site that waits for `load`, for example to remove a loading screen. The **Pemasangan** page has a replacement for the tag that starts Tara after `load`. It misses more of the early errors. In Next.js, use `strategy="lazyOnload"`.

Both snippets are inline scripts, so a Content Security Policy must allow them.

Each site also has a report page of its own, `https://report.example.com/r/<site key>`, for when the site itself is down.

To let Tara read code, connect a repository on the site's page and turn code access on. Access is off by default and set per site. `cloud` sends the relevant files, the reports and your notes on earlier proposals to the configured provider. `local` uses a model in your own network. Files such as `.env`, keys and database dumps are never read.

### Pass on who is signed in

This is optional. It lets a signed-in visitor see their own reports on any device, and shows staff a verified name. An owner creates the secret under **Identitas pelapor** on the site's page, which also shows how your server builds the token. In the browser, hand Tara a function that fetches a fresh token:

```js
function connectTara() {
  Tara.identify(async () => {
    const answer = await fetch("/api/tara-token") // your own endpoint
    if (answer.status === 401) return null        // nobody is signed in
    if (!answer.ok) throw new Error("no token")
    return await answer.text()
  })
}
if (window.Tara?.identify) connectTara()
else addEventListener("tara:ready", connectTara, { once: true })
```

- Return `null` only when nobody is signed in. A function that fails or takes longer than 4 seconds means "unknown", and the report is still sent without an identity.
- Call `Tara.logout()` when someone signs out without a page load. Otherwise the next person at the same computer can see the earlier reports until Tara asks again.
- `Tara.setContext({ release: "2.4.1" })` adds your app version to reports. It needs no identity.

## Run it for real

[Dockerfile.hub](Dockerfile.hub) builds the whole server. It needs two HTTPS addresses that point to the same service: one for staff and one for the report forms. Keeping them apart keeps the public forms away from staff sessions. Tara refuses to start on public addresses when both are the same.

```sh
docker build -f Dockerfile.hub -t tara-hub .
docker run -d --name tara -p 127.0.0.1:8080:8080 -v tara-data:/data \
  -e TARA_HUB_ORIGIN=https://tara.example.com \
  -e TARA_INTAKE_ORIGIN=https://report.example.com \
  -e TARA_SECRET=<at least 32 random characters> \
  tara-hub
```

Put a reverse proxy with HTTPS in front of it that passes the original `Host` header. `/health` answers on every host name.

**Create your account at once.** The first person who signs up becomes the owner. After that, people join by invitation. Then invite a second owner, so that one can help the other with a lost password.

### Settings

Tara reads environment variables. A local start without Docker also reads `.env` in the project folder. [.env.example](.env.example) lists the common ones first. The rest of that file belongs to the older programs.

| Variable | Meaning |
| --- | --- |
| `TARA_HUB_ORIGIN`, `TARA_INTAKE_ORIGIN` | The staff address and the report address |
| `TARA_SECRET` | Signs the forms. Generated in the data folder when empty |
| `TARA_DATA_DIR` | Data folder. `/data` in the image, `var/hub` otherwise |
| `TARA_CLIENT_IP_HEADER` | The header in which your proxy puts the visitor's address, for example `X-Real-IP`. Set it only if the proxy replaces a value sent by the visitor. While it is empty, all visitors behind a proxy share one limit, and wrong passwords from one of them can block sign-in for everyone |
| `TARA_TRIAGE_ROUTE` | Who sorts reports: `off` (default), `openrouter` or `local` |
| `TARA_CLOUD_ROUTE` | Who analyses code for sites with `cloud` access: `off` (default), `openrouter`, `openrouter-tee` or `tinfoil`. For `tinfoil`, also pass `--build-arg TARA_CLOUD_ROUTE=tinfoil` to the build |
| `OPENROUTER_API_KEY`, `TINFOIL_API_KEY` | Keys for those routes |
| `TARA_BUDGET_USD` | Ceiling for all model calls per UTC day. Default 2.50 |
| `TARA_OPEN_SIGNUP` | `true` lets anyone create an organisation. Default `false` |
| `TARA_LOCAL_REPOS` | A folder on the server with Git repositories that owners may connect. Cannot be combined with open sign-up. Needs Git on the server. The Docker image does not include it, so use this only when you run Tara without Docker |
| `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`, `GITHUB_PRIVATE_KEY_FILE` | The GitHub App described below |

Some wrong values, such as an address without `https://` or an unknown route, stop the start. Others do not, so compare the log line `Tara is ready` with what you set.

The `openrouter` route uses DeepSeek V4.1 Flash at Modal for reports and for code. Open OpenRouter's privacy settings and choose **ZDR only** for "all other models", the group that includes DeepSeek. Tara asks for zero data retention with every request, but OpenRouter's default for self-serve accounts still allows endpoints that keep prompts to investigate abuse.

`openrouter-tee` sends code through OpenRouter to the same model in a Tinfoil enclave. Tara does not check that enclave itself. Only `tinfoil` does. In December 2026 OpenRouter refused that endpoint while the account was set to **ZDR only**, with "Provider ZDR not verified". When a provider is refused, the server log shows `HTTP 404, no allowed endpoint`.

### GitHub App

Owners can connect GitHub repositories after you register an app for your server. On GitHub, open **Settings > Developer settings > GitHub Apps > New GitHub App**:

- Callback URL: `<TARA_HUB_ORIGIN>/api/github/callback`
- Turn on **Request user authorization (OAuth) during installation**
- Webhook: turn off **Active**
- Repository permissions: **Contents: Read-only** and nothing else. GitHub adds Metadata itself. For each read, Tara asks for a short-lived token for that one repository and refuses one that allows more
- Installation: "Any account" if the repositories belong to more than one account

Copy the App ID, the client ID and a new client secret into the variables. `GITHUB_APP_SLUG` is the last part of the app's public address, `https://github.com/apps/<slug>`. Generate a private key, place the `.pem` file in the data folder and set `GITHUB_PRIVATE_KEY_FILE` to its path, for example `/data/github.pem`. Restart the server.

To offer another repository of the same account later, add it in the settings of the installed app on GitHub and press **Hubungkan GitHub** again. For a repository on another account, first install the app there from `https://github.com/apps/<slug>`. Tara may then show that the link has expired. Press **Hubungkan GitHub** again.

### Railway

Create a service from the repository with these settings:

- Variable `RAILWAY_DOCKERFILE_PATH=Dockerfile.hub`, plus the settings above with `TARA_CLIENT_IP_HEADER=X-Real-IP`
- A volume mounted at `/data`
- Two domains on the service, one for each address
- Health check path `/health`

Then check that Railway replaces a made-up header. Run this against your staff address:

```sh
for i in $(seq 61); do curl -s -o /dev/null -w '%{http_code}\n' -H "X-Real-IP: 203.0.113.$i" https://tara.example.com/api/invites/x; done
```

The last answer must be 429. If it is 404, remove `TARA_CLIENT_IP_HEADER`.

`railway volume files upload ./github.pem /github.pem` puts the GitHub key on the volume. A service with a volume is offline for a moment during each deployment. If a new start fails, it stays offline until you correct the setting or roll back.

### Stop, back up, recover

**Stop.** Create an empty file named `STOP` in the data folder. All model calls and code reads stop until you delete it. Reports are still accepted.

**Back up.** Everything is in `hub.db` in the data folder. Do not copy that file by itself while the server runs. This makes a complete copy:

```sh
docker exec tara python -c "import sqlite3; sqlite3.connect('/data/hub.db').backup(sqlite3.connect('/data/copy.db'))"
```

Move the copy off the server. Keep `TARA_SECRET` (or `secret.key`) and the GitHub key as well. On Railway you can also turn on a schedule in the service's Backups tab. None is active at first, and wiping the volume deletes its backups. Make a backup before every update, because changes to the database are applied at the start and cannot be undone.

**Restore.** Put the copy in a new folder as `hub.db`, together with `secret.key` if you use it, point `TARA_DATA_DIR` at that folder and restart. The old database stays where it was.

**Recover an account.** An owner can make a reset link for anyone else on the **Tim** page. If the only owner has lost the password, run this on the server:

```sh
docker exec tara python -m tara.hub.recover owner@example.com
```

It prints a link that works once within 24 hours. On Railway, open a shell with `railway ssh` and run the part that starts with `python`.

### Run it without Docker

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix hub ci
npm.cmd --prefix hub run build
npm.cmd --prefix widget ci
npm.cmd --prefix widget run build
.\.venv\Scripts\python.exe -m uvicorn tara.server:create_app --factory --port 8080 --no-access-log
```

Without settings this serves staff at `http://localhost:8080` and forms at `http://127.0.0.1:8080`, on this computer only. Keep it to one process. Access logs stay off because invitation codes are part of the addresses.

## Use a model on your own computer

With the `local` route, reports and code go to a model server in your own network and to nobody else. [scripts/local_model.ps1](scripts/local_model.ps1) prepares llama.cpp with Qwen4-35B-A3B:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\local_model.ps1 -CheckOnly
powershell -ExecutionPolicy Bypass -File scripts\local_model.ps1
```

The first command only checks the program, disk space, memory and port. The second asks before it downloads about 31 GB. Then set `TARA_TRIAGE_ROUTE=local`, choose `local` as the code access of a site, and test the connection:

```powershell
.\.venv\Scripts\python.exe -m tara.ai.check local
```

`TARA_LOCAL_MODEL_URL` (default `http://127.0.0.1:8081/v1`) and `TARA_LOCAL_MODEL` select another server or model with an OpenAI-compatible interface. Only loopback and private addresses are accepted. This route has been tested with a stand-in server. This repository holds no result from the real model, so check its answers and speed on your own hardware first.

## Checks

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests/hub -q
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/hub -q
```

The first test run covers the hub and the second one the older applications. [GitHub Actions](.github/workflows/ci.yml) runs both and builds the two front ends. No test calls a real model, GitHub, Slack or Discord.

These open a real browser and need built front ends. The first and third use an installed Chrome or Edge. The second needs `python -m playwright install chromium` once:

| Command | What it checks |
| --- | --- |
| `python widget/check_widget.py` | The report button and form on sites with different settings |
| `python hub/check_ui.py` | The staff pages against a stand-in API |
| `python kit/check_flow.py` | The whole path in the test kit. Start the kit with `-Reset` first |

`python eval/hub/run.py --route scripted` sorts 60 invented reports and writes a new file in [eval/hub/results](eval/hub/results). Each file names its route. A scripted run tests the path and the rules, not a model.

### Results with a real model

All runs used DeepSeek V4.1 Flash on 23 December 2026. The two routes gave these results:

| Run | Result |
| --- | --- |
| `openrouter-tee`: [Blind test of code proposals](eval/blind/20261223.json): 12 faults and 4 reports that need no code change, in Python, Node, TypeScript and Go | 11 of 12 faults repaired, checked with hidden tests and each repository's own tests. No change proposed for the other 4. A search took 5 to 24 seconds |
| `openrouter`: [the same 16 cases again](eval/blind/20261223-modal.json), no longer blind | 11 of 12 faults repaired in each of three rounds with reasoning effort "medium". That effort was chosen with these cases, after a round with "high" repaired 9 of 12. One wrong change with confidence "high" in the 48 searches. No change proposed for the 4 reports without a code fault, but one of them always ran into the token limit. A search took 9 to 61 seconds, or up to two minutes at that limit |
| `openrouter`: [sorting 60 invented reports](eval/hub/results/20261223-013748-openrouter.json) | 60 of 60 as expected |

The pass line of the blind test was fixed before the cases were opened, and every case ran once. The one miss in the blind test replaced a crash with a clear error message instead of repairing the cause, with confidence "medium". The repositories are fictional and small, 72 to 91 files. The 60 reports were known while Tara was being built. Expect lower numbers on your own code, and test every proposal.

## Where things are

| Path | Contents |
| --- | --- |
| `tara/server.py`, `tara/core`, `tara/hub`, `tara/intake`, `tara/ai`, `tara/repo`, `tara/analysis` | The hub server |
| `hub/`, `widget/` | Staff pages, report button and form |
| `kit/` | The local test kit and its sample sites |
| `tests/hub/`, `eval/hub/`, `eval/blind/` | Tests, invented reports and the blind test |

## The older practice portal and shop

The repository also holds an earlier version of Tara: a practice portal with synthetic applications (`tara/*.py`, `workapps/`, `portal/`) and Sela, a demonstration shop (`shop/`, `storefront/`). They are separate programs and share no data with the hub. Sela sells nothing: no payment or delivery takes place. It can load the hub's report button through `TARA_WIDGET_ORIGIN` and `TARA_SITE_KEY`, which must be set together.

[Dockerfile.sela](Dockerfile.sela) builds both and serves the shop at `/` and the portal at `/tara/`:

```sh
docker build -f Dockerfile.sela -t sela .
docker run --rm -p 127.0.0.1:8090:8080 sela
```

The recorded runs in [reports](reports) and the [user guide](output/pdf/User_Guide.pdf) describe these older programs, not the hub.
