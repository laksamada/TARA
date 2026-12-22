# Tara product requirements

Tara takes in problem reports from any website, works out what happened, and gives developers a change to review. One owner can run it for many sites.

## Problem

An employee who hits a broken page can describe it in one sentence. IT needs to know which site, what the browser saw, who else is affected and whether code must change. Owners with several sites repeat this work in several places.

## People

| Person | Needs | Evidence of success |
| --- | --- | --- |
| Reporter | Report from the page that failed, without an account or technical words | A receipt within two seconds, a plain answer, and a question after release: "Sudah bisa?" |
| Owner | See every site in one place and decide who may do what | Sites, people, limits, code access and activity are managed in the hub |
| IT | Answer what needs a person | A queue with the evidence, replies and a named contact |
| Developer | Understand a fault and judge a proposed change | Evidence, cause with file and line, exact diff, and an untested label until someone tests it |

## Required behaviour

1. **Install with one line.** A script tag with a public site key works on ordinary websites. A hosted report page covers a site that is down.
2. **Save first.** Every understandable report is stored and acknowledged before any model runs. Private text is masked, never used as a reason to refuse.
3. **Route honestly.** Tara quotes a project note, asks one short question, marks a code problem, or sends the report to a named person. When the model is unavailable, a person gets it.
4. **Join only proven repeats.** Reports share a problem when the same technical signature was observed. Similar wording is a suggestion.
5. **Propose, never impose.** Code access is off by default. A developer or owner starts each code analysis. Tara reads one repository at one commit and proposes edits to existing files. A person approves the exact bytes and downloads a patch. Tara never merges, pushes or deploys.
6. **Close on evidence.** Verified requires a release plus a reporter's yes or a recorded staff check. Silence is shown as unconfirmed.
7. **Keep code private from reporters.** Reporter responses never include code, file names, diffs or other people's reports.
8. **State who processes code.** Every project shows the processor before access is turned on. Only the local route keeps code away from third parties.
9. **Separate customers and sites.** Organisation and project checks apply to every record. Limits and budgets are per project.

## Version 1 limits

Not included: automatic pull requests, direct actions on a customer's server, packaged WordPress or Shopify plugins, a native desktop application, email delivery, two-factor sign-in, billing and company single sign-on. The hub can be installed as a web app. Tara does not run customer code, so every proposal is untested until the site's own process tests it.

The local model route is implemented and covered by tests against a stand-in server. It has not been run with the real Qwen weights.

[Architecture](ARCHITECTURE.md) · [Contract](docs/CONTRACT.md) · [Status](TODO.md)
