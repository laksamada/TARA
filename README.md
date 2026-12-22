# Tara

Tara is an IT ticket resolution engine that helps employees report broken software and helps IT teams verify a fix across affected users.

[Open Tara](https://tara-production-8d7b1953.up.railway.app/tara/) · [Watch in Indonesian](launch/TARA-ID.mp4) · [Watch in English](launch/TARA-EN.mp4) · [Browser recording](launch/TARA-Portal.mp4) · [User guide](output/pdf/User_Guide.pdf)

[![Tara asks why a report will not download](launch/TARA-Cover.png)](launch/TARA-ID.mp4)

## What happens to a report

A person who sees an error after submitting a form cannot tell whether it is safe to send again. A failed download can affect everyone using the same exporter. Tara checks what the application actually did and connects reports to a shared defect when it can reproduce that defect.

- **Check an expected rule.** A missing document selection stops a submission. Tara checks that nothing was saved and explains how to proceed.
- **Prevent a repeat failure.** The old CSV writer joins fields with commas. The replacement uses Python’s CSV writer. Tara reproduces the defect on the affected data and checks the reviewed candidate. One activation changes the writer for the workspace. A server read and new input must pass before Tara reports success.
- **Hand over a code defect.** A confirmation fails after a successful save. Tara reads the committed result and points to the incorrect field in the reviewed function. The development team receives reproduction steps. The ticket stays open.
- **Keep uncertainty visible.** New application failures go to IT when the evidence or access is insufficient. Business analysis, shopping questions and access requests do not trigger an application change.

## Try it in the browser

1. Open [Laporan mingguan](https://tara-production-8d7b1953.up.railway.app/tara/#app/reports) in a fresh practice workspace. A real CSV validation failure has disabled the first download.
2. Choose **Laporkan masalah**, enter “Laporannya nggak bisa diunduh” and send. Open **Buka aplikasi** after verification and download the CSV.
3. Expand **Buat laporan dengan data sendiri** and enter a fictional name such as `Festival "Sore", Palu`, 373 visits and 51 signups. Download the new period. Compare all fields with **Data sumber**. The complete name should occupy one cell.
4. Use **Undang rekan** to share the workspace with a separate browser. The invitation expires after 15 minutes and works once. The reports app shares its period and release. Each person keeps a private inbox.
5. Open [Formulir internal](https://tara-production-8d7b1953.up.railway.app/tara/#app/forms). Send once with no selection, then select a document and send. Use **Laporkan masalah** on each attempt. Compare the validation guidance with the developer handoff.

The live site is a practice environment with synthetic applications. A separate new workspace starts from its own initial releases. Use invented data only. Connecting a company’s application requires an operator-provided connector, access policy, diagnostic checks and tests. Tara cannot edit arbitrary source, run commands or promote an unreviewed release.

[Sela](https://tara-production-8d7b1953.up.railway.app/) is a separate storefront with accounts, a product catalogue, carts, order history and a technical reporting form. Orders are for testing. No payments or deliveries take place. Its order view reads committed history. The help worker cannot change an order.

## Run locally

Use Python 3.12, Node.js 24 and npm 11. Start PowerShell in the folder containing `Dockerfile`. These steps install both front ends and keep an existing local configuration.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
npm.cmd --prefix storefront ci --no-audit --no-fund
npm.cmd --prefix storefront run build
npm.cmd --prefix portal ci --no-audit --no-fund
npm.cmd --prefix portal run build
.\.venv\Scripts\python.exe -m uvicorn shop.main:create_app --factory --host 127.0.0.1 --port 8080
```

Open [the local portal](http://127.0.0.1:8080/tara/) or [the local store](http://127.0.0.1:8080/). The example configuration uses local rules and disables promotions. To reproduce the approved CSV change, set `$env:WRITE_ENABLED = "true"` in the practice server shell before launch. With changes disabled the confirmed defect goes to developers.

| Setting | Purpose |
| --- | --- |
| `DATA_DIR` | SQLite files. Defaults to `var` locally. Railway mounts its persistent volume at `/data`. |
| `MODEL_PROVIDER` | Use `mock` for offline rules. Use `openrouter` with `OPENROUTER_API_KEY` and the tested `MODEL_ID` for live inference. |
| `BUDGET_USD` | Local inference spending limit. The application caps the setting at US$2.50. |
| `WRITE_ENABLED` | Allows reviewed procedures whose other checks pass. Creating `STOP_WRITES` under `DATA_DIR` blocks new promotions. |
| `JIRA_*` | Optional server-side Jira Cloud integration. Follow the [operator guide](docs/Jira.md). |
| `ELEVENLABS_*` | Optional local voice generation. The two animated films include narration and optional captions. The browser recording includes music and optional Indonesian captions. |

## How it works

FastAPI serves the Vite and React portal at `/tara/` and the Next.js storefront at `/`. This keeps browser sessions and API calls on one origin. SQLite transactions protect version changes and persist the work queue. Strict Pydantic schemas limit the choices available to DeepSeek through OpenRouter. Application code validates authorization and evidence independently.

The release uses one service and one persistent volume. The [architecture](ARCHITECTURE.md) describes the integration boundary and the limitations of this arrangement. Earlier simulator modules remain as compatibility tests. The deployable files come from `scripts/release.py`.

## Verify a clean installation

Run the following from the project root after building both sites. Use a fresh output filename for each evaluation.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m scripts.check_tara --output .local/my-offline-run.json
.\.venv\Scripts\python.exe -m scripts.check_regression
.\.venv\Scripts\python.exe -m scripts.check_support --no-save
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -B -m portal.check_ui
$env:PYTHONPATH = "$PWD"
.\.venv\Scripts\python.exe -B scripts/storefront/handoff.py
.\.venv\Scripts\python.exe -m scripts.release
```

The final command checks the staged application with disposable databases before returning a local upload path. It does not publish. Run `python -m scripts.check_prevention` to repeat the tests against three intentionally broken copies. The [evaluation procedure](skills/tara-evaluation/SKILL.md) covers live calls and the Railway verification.

## Evidence and delivery

| Evidence | Result |
| --- | --- |
| [Automated checks](reports/tara-tests.json) | 396 passed, including 92 in `test_tara.py`. |
| [Local rules](reports/tara-mock-r5.json) and [OpenRouter](reports/tara-live-r5.json) | Each matched 40 expected outcomes. The live pass used 21 model calls. |
| [Regression and concurrency](reports/tara-regression.json) | 3,600 fresh rows matched after restart. Four simultaneous reports shared one change in each of 30 workspaces. |
| [Restart and Calc import](reports/tara-restart/verification.json) | With promotions disabled after restart, a new teammate downloaded four periods. All 42 cells matched. See the [second CSV](reports/tara-restart/laporan-2.csv) and its [Calc import](reports/tara-restart/laporan-2.xlsx). |
| [Staged release](reports/tara-release.json) and [rejection tests](reports/tara-prevention.json) | The 98-file package passed. False availability, a large-export regression and a new-submission regression each blocked a test copy. |
| [Railway](reports/tara-railway-r5.json) | Two browsers shared one correction and verified three periods. A stale download returned HTTP 409. |
| [Sela technical intake](reports/sela-technical-openrouter-r4.json) | 25 cases passed. The live Jira destination remains unverified. |

The staged checksum identifies the files used for the Railway release. Rebuilding Sela creates a new Next.js build identifier in HTML and manifest paths. A fresh build can have a different checksum even when the source and behavior match.

See the [testing report](output/pdf/Testing_Evaluation_Report.pdf), [architecture PDF](output/pdf/Arsitektur_Tara.pdf), [market comparison](docs/Kajian_Resolusi_Insiden.md), [film sources](launch/README.md) and [delivery notes](TODO.md).
