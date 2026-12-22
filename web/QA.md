# Portal quality checks

The 20 December 2026 checks used the local Next.js export with FastAPI, disposable SQLite data and the mock provider. Playwright controlled Chromium 149.0.7827.55 on Windows. Both `npm.cmd --prefix web run build` and `npm.cmd --prefix web run typecheck` passed. The export's index SHA-256 was `57E24D58F4DECF99C7B643FCA929F278E2548A45831D94BDF1FF17DE54056606`.

The [design direction](../DESIGN.md) sets ENERGY 1, RHYTHM 2 and MOTION 2. The employee's immediate task is to identify the failed CSV download and ask for help. IT staff need the responsible person, observed condition and allowed next action. A light workspace keeps the pages readable during daytime use. Fira Sans carries the instructions and Fira Code separates references from descriptions.

## Browser coverage

| Check | Result | Evidence |
| --- | --- | --- |
| Employee workflow | PASS | The failed CSV request returned 409. After a verified recovery the same campaign produced a readable CSV with its daily values. |
| Lost submission response | PASS | The browser test discarded the first response after the server saved the ticket. The draft survived, the retry reused its key and the reporter saw one ticket. The intentional network failure appeared in the browser console. |
| Clarification | PASS | Operations received one question, identified the order in a reply and returned to the updated shipment page. |
| Handoff | PASS | HR reported a blank confirmation. The developer claimed the open ticket, saved a note and assigned IT Support. The developer view returned to its queue. |
| Manual resolution | PASS | IT recorded evidence and a reporter summary. The reporter opened a linked follow-up. A separate claim before automated action exposed the manual recovery control and produced a verified manual closure. |
| Navigation | PASS | Keyboard Escape returned focus to both dialog triggers. Browser Back restored focus to the previously selected ticket. Search, filter reset, status and service filters changed the visible rows. |
| Chart | PASS | Visits, orders and conversion selections changed the series. Home and ArrowRight changed the selected day. Narrow monthly labels stopped overlapping after evenly spacing the ticks. |
| Mobile and desktop | PASS | The campaign page had no horizontal overflow at widths 320, 360, 375, 390, 540, 630, 768, 801, 980, 1024, 1280 and 1440 CSS pixels. All twelve profiles fit at 320 pixels. The order subtotal stayed on one line. |
| Automated accessibility | PASS | axe-core 4.14.1 reported zero violations across 30 page, role and state scans with WCAG A/AA and best-practice tags. Checks included both dialogs, team notes, transfer, evidence, related ticket, automatic and manual closure. |
| Motion | PASS | Chromium recorded independent blink and hand transforms during diagnosis, verification and closure. Reduced motion used the static mascot after recovery. |

## Delivery gate

| Hard gate | Result | Evidence |
| --- | --- | --- |
| R-02 | PASS | Source scan found no em dashes in the UI. |
| R-03 | PASS | The width checks above include the 320-pixel order subtotal and 20-day chart. |
| R-17 | PASS | Campaign totals and rates use the simulator's daily visits and order counts. |
| R-18 | PASS | The profile chooser names the demo accounts. There are no testimonials. |
| R-23 | PASS | The supplied elephant copied to `public/tara.png` matched its source hash. Profile initials come from authorized account names. |
| R-24 | PASS | Navigation hashes open the affected site, ticket list, ticket detail or independent report form as permitted. |
| R-25 | PASS | The automated contrast checks passed after removing the fade from evidence text. |
| R-26 | PASS | Browser checks exercised download, submission, reply, filtering, staff controls, related tickets, profile changes and modal cancellation. |
| R-27 | PASS | The empty queue explains how reports arrive. Startup, submission and failed download each show their current state. |
| R-28 | PASS | The support page offers direct reporting. No FAQ appears. |
| R-32 | PASS | Visible focus, dialog dismissal, chart keyboard controls and queue focus restoration worked in Chromium. |
| R-33 | PASS | Components, event handling and responsive styles live in the source tree. |
| R-34 | PASS | Both the site and the portal use the light palette in the shared design. |
| R-35 | PASS | The static build and interaction checks above passed against the local API. |
| R-36 | PASS | The footer identifies simulation mode. All QA numbers refer to the local checks described here. |
| R-37 | PASS | The existing design document set the typography, colors, layout priorities and motion levels before implementation. |
| R-38 | PASS | Profiles, file counts, ticket events, order details and leave periods come from the synthetic service. |
| R-39 | PASS | The document declares Indonesian. Native controls have labels, disabled states and focus rings. The two dialogs use native focus containment. |
| R-40 | PASS | Mascot images reserve their dimensions and use high fetch priority. The export serves fonts and scripts from the same origin. |

| Purpose gate | Result | Design choice |
| --- | --- | --- |
| R-01 | PASS | The chart's fill fades toward its zero baseline to separate the measured area from the axes. |
| R-04 | PASS | Phosphor's filled and outline variants distinguish active views, file status and package progress. |
| R-06 | PASS | Fira Sans gives the Indonesian labels distinct word shapes. Fira Code supports character comparisons in operation IDs. |
| R-07 | PASS | The chart alone uses horizontal guides to map values to ticks. |
| R-08 | PASS | Route chevrons indicate that the row opens a detail view. |
| R-09 | PASS | Every colored status includes the actual ticket state and an icon. |
| R-10 | PASS | Opaque surfaces preserve legibility behind the two modal backdrops. |
| R-12 | PASS | Only an open dialog casts a shadow over the page. |
| R-13 | PASS | No glowing elements compete with the report action. |
| R-14 | PASS | The campaign chart, contextual support and report rows have separate roles and sizes. |
| R-19 | PASS | Status transitions trigger short gestures once. The support panel rests between changes. |
| R-22 | PASS | Tara uses the supplied character in the support flow. |

| Liveliness | Result | Evidence |
| --- | --- | --- |
| Dials | PASS | ENERGY 1 keeps staff screens quiet. RHYTHM 2 separates summaries and detail. MOTION 2 cues recorded transitions. |
| Focus | PASS | The reporter sees the failure beside a direct report action. The queue names the next owner. |
| Space | PASS | A wide evidence column supports comparison. Small screens stack values under their labels. |
| Accent | PASS | Blue directs the next action. Green, amber and red encode outcomes with text. |
| Identity | PASS | Tara pauses the wave while verification is pending and completes it after the server closes the ticket. |

| Quality locks | Result | Evidence |
| --- | --- | --- |
| C-1, R-31 | PASS | The component choices follow the workflow and the reasons recorded above. |
| C-2 | PASS | The controls exercised real application requests or changed visible state. |
| C-3, R-05 | PASS | The page starts with the affected task and the matching support entry point. |
| C-4 | PASS | Keyboard, narrow screens, empty lists and retry behavior were tested. |
| C-5 | PASS | The UI reads status and evidence from the server. Only the server can confirm closure. |
| R-11 | PASS | Controls use a 6-pixel radius, panels use 10 pixels and account initials use circles. |
| R-15 | PASS | Actions name their outcome, including “Laporkan masalah” and “Tutup dengan bukti”. |
| R-16 | PASS | UI copy describes the next task or the observed issue. |
| R-20 | PASS | The mascot, page context and verified order or export state connect the views. |
| R-21 | PASS | A single light palette supports routine office use and review of dense evidence. |
| R-29 | PASS | Slate and white form the base. Blue marks primary actions and semantic colors label the measured state. |
| R-30 | PASS | The campaign view uses a report-specific layout with Tara alongside the affected file. |

Browser checks cover Chromium with simulated viewport widths. Physical devices, other rendering engines, human usability sessions and screen-reader sessions remain untested. Automated scans do not establish complete accessibility conformance.
