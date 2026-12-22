---
name: tara-evaluation
description: Test Tara incident scope, known defects, unknown symptoms, regression prevention, access boundaries, handoff and deployment using separate local and live evidence.
---

# Evaluate Tara

Start at the repository root. Follow [the installation procedure](../../README.md) and build both web clients. Use Python 3.12 in the project virtual environment with assertions enabled. Keep the reviewed fixtures and old results intact. Give each new run a fresh path.

## Offline

1. Read [the acceptance cases](../../eval/tara-v3.json). Do not leak the expected outcome into the model. Use invented reports in everyday language and compare business ambiguity, expected validation, an unfamiliar technical failure, a confirmed defect with a procedure and a defect outside the grant.
2. Run `python -m pytest tests -q`. Include the policy, source integrity, concurrent worker, authorization, stop switch, crash recovery, denial and Jira mock tests. Keep media generation and paid calls outside this command.
3. Run `python -m scripts.check_tara --output reports/my-offline.json` and `python -m scripts.check_support --suffix=-myrun`. For an ephemeral store check use `--no-save`. Verify the stores, outbox, operation count and public answers as well as the expected status.
4. Run `python -m scripts.check_regression`. Check original input preservation, cross-workspace isolation and a restart. Compare old and new exports with a separate reader. Verify distinct triggers and fresh fields. Four simultaneous reports must share a problem and a single change. Use `--output reports/fresh-regression.json` to keep a separate result. The same run checks previously saved form references, 10 new users, 12 validation failures and 36 distinct records.
5. Install Chromium with `python -m playwright install chromium`. Run `python -B -m portal.check_ui`. Set `$env:PYTHONPATH = "$PWD"` and run `python -B scripts/storefront/handoff.py`. Check reporter privacy, focus, accessible names, reduced motion, generated files and the developer flow. Use temporary stores.
6. Reproduce setup with `python -m scripts.bundle --clean-copy` and work in the printed directory. Install dependencies again. Run both builds, both type checks, `python -m scripts.release` and the offline checks there. Keep secrets out of this directory. The release command runs the regression checks on the staged files before returning a path. To exercise deliberate regressions, run `python -m scripts.check_prevention --output reports/fresh-prevention.json`. It uses temporary copies and rejects unexpected failure reasons.

## Optional independent import

When LibreOffice is installed, run `python -m scripts.check_restart --output .local/another-import`. Use `--soffice` to specify the executable if needed. Use a new destination each time. This runs two distinct server processes on loopback. The first permits the reviewed change. The second disables promotions and accepts a newly invited reporter. The test checks session persistence, a private report, a stale download and a single operation across four periods. It uses an isolated LibreOffice profile with the [CSV import options](https://help.libreoffice.org/latest/en-US/text/shared/guide/csv_params.html) for comma-separated UTF-8 with double quotes. The test reads the exported XLSX cells and checks every value against its source. The [original results](../../reports/tara-restart/verification.json) include both file hashes. The XLSX files are import evidence. The portal serves CSVs.

## Live verification

When live model evaluation is authorized, use the local service environment with a valid budget. Run `python -m scripts.check_tara --live --output reports/my-live.json` and `python -m scripts.check_support --live --suffix=-myrun`. Inspect the route, failed calls, case distribution, evidence and usage. A provider outage must leave uncertain reports with IT. Compare to the offline run. Preserve and explain discrepancies.

After an authorized Railway deployment, use `python -m scripts.capture_tara --live --output reports/my-railway.json` against the approved practice site. This creates synthetic cases. Check two private tickets, one shared problem, three actual downloads, fresh input, stale and cross-user requests, a validation and an open developer issue. Do not publish a Jira issue or release a developer change during this check.

Separate technical verification, guidance, unresolved work, operator actions and external delivery. A successful write, a changed label or a Jira key alone cannot establish recovery. See [the evaluation report](../../output/pdf/Testing_Evaluation_Report.pdf).
