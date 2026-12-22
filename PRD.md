# Tara product requirements

## Problem

Employees can describe a broken screen in one sentence. The IT team needs to know which application failed, what the software already committed, who else is affected and which actions the service owner permits. A single successful retry gives the team little evidence about the next request.

## Users

| Person | Task | Evidence of success |
| --- | --- | --- |
| Employee | Report an application problem without reading logs. | The employee sees what happened, what to do next and whether the request was saved. |
| IT support | Investigate a new symptom, an ambiguous report or a blocked operation. | A private queue exposes the reported behavior and the checks completed so far. |
| Developer | Reproduce a defect without retrying a business transaction. | One problem groups related reports and carries the source location, failing behavior and acceptance checks. |
| Service owner | Decide which procedures may run in each application. | The backend enforces permissions and checks the outcome independently of the model. |

## Required behavior

1. **Check scope first.** Accept software failures, degraded features, inaccessible websites and stale screens. Ask what failed when a number alone looks wrong. Leave business analysis, customer care and new access requests with their owners.
2. **Collect only relevant evidence.** Bind each observation to the current workspace, user, project and version. Require an unambiguous reference before inspecting saved requests.
3. **Keep expected behavior distinct.** Explain a required field or an observed stock limit. A successful explanation counts separately from a verified fix.
4. **Reproduce the failure.** Test a failing input and a control. Check the data contract before attributing a fault to a known writer. Only the approved procedure may change the release used by the entire affected workspace.
5. **Verify new work.** Read the exported bytes through the application and compare the fields to their source. Check new inputs, related tickets and another period. Block a stale browser from receiving a file for a different period.
6. **Escalate with evidence.** A confirmed code defect without permission goes to the assigned developers. Ambiguity and unsupported faults go to IT. Handoff, a model recommendation or a Jira state cannot certify recovery.
7. **Preserve privacy.** Invited reporters can share an application release. Their reports and form submissions stay private. The server sends a filtered symptom and bounded signals to the model.

## Delivered scope

The public practice portal has a weekly report and a document form. Each fresh workspace starts with reproducible failures. Sela is a separate example store with technical intake and persistent account and order data. A missing connector leaves a report with IT. New companies need their own integration, access controls and tests.

The engine cannot author unrestricted patches, run arbitrary queries, change order status, operate a shell or deploy to production. The reviewed CSV implementation ships with the application. Only a trusted human operator can approve the reviewed form release. A real Jira Cloud publication and a comparative study with a company service desk remain unverified.

[Acceptance evidence](output/pdf/Testing_Evaluation_Report.pdf) · [Technical design](ARCHITECTURE.md) · [Industry comparison](docs/Kajian_Resolusi_Insiden.md)
