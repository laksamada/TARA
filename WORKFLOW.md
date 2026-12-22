# Tara workflow

## Work within the existing scope

Read the [product scope](PRD.md), [architecture](ARCHITECTURE.md) and [current status](TODO.md). Start from the observed symptom. Reproduce it on the affected version and keep a valid control. Use an isolated store for development. Preserve user files, previous test results and production data.

For a product or policy change, update the matching document. Run the smallest failing case, its neighbors, then the full relevant checks. Record verification in `TODO.md`. Follow the Git flow in [AGENTS.md](AGENTS.md).

## Development

- Follow [README.md](README.md) to install dependencies. Start the API through `shop.main:create_app`. It serves compiled files from both clients.
- Keep local changes disabled by default. Set `WRITE_ENABLED=true` only in a practice environment approved for release testing. Disable new promotions with a `STOP_WRITES` file in the active data directory.
- Use [tara-evaluation](skills/tara-evaluation/SKILL.md) for outcome and browser checks. Never use production accounts for fault injection.
- Keep the voice, captions, timestamps and ticket evidence in sync with [tara-animation](skills/tara-animation/SKILL.md). A local operator run must visibly identify simulated approval.
- Keep the current working tree if a test fails. Diagnose the failed assertion and preserve its result. Re-run with a fresh output name.

## Review boundaries

A verified procedure can change only the application version its profile authorizes. A new provider, a larger budget, a production source change or a message to an external team requires the corresponding owner’s authority. An existing authorization covers its stated scope.

For reviewed developer problems, inspect `python -m tara.ops queue` and `python -m tara.ops show PB-…` in the trusted service environment. Use `show TA-…` for a single portal ticket. Use `python -m shop.ops show <id>` for a Sela report. Keep personal data in the restricted system. See [Jira operations](docs/Jira.md) before publishing.

## Release and verify

1. Build `storefront` and `portal`. Run the clean-source and browser checks from the evaluation procedure.
2. Run `python -m scripts.release --output reports/<fresh-name>.json`. The check imports the staged application in a separate process, tests the writer and the form with disposable databases, and returns the directory only after success. Use `python -m scripts.check_prevention` to exercise three failing copies. Check the returned directory and checksum. Only those staged files belong in the Railway upload. The service needs the current persistent volume, runtime settings and one worker process.
3. For an authorized deployment, confirm the intended project and service with the Railway CLI. Upload the returned directory as the root of the build. Keep secrets in Railway service variables. Do not ship a local environment file.
4. Check the deployment status, `/health`, `/tara/` and the store. The health endpoint tests the store database. A passing browser test provides separate evidence for the portal.
5. Run `python -m scripts.capture_tara --live --output reports/<fresh-name>.json` only on the authorized practice service. It creates isolated sessions and technical test records. It does not publish Jira issues or approve developer releases.
6. If a release fails, suspend changes, retain the evidence and restore the previously verified service release using the same volume. Recheck permissions and application data before resuming promotions.

## Package

Run `python -m scripts.bundle --clean-copy` for a separate source tree, then `python -m scripts.bundle` for the deliverable. The ZIP contains source, tests, example settings, evidence, PDFs and films. Review the selected files whenever a new asset or test is added. The script validates checksums, paths and known local credentials.
