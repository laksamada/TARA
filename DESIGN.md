# Tara visual design

## Reporter experience

The first screen asks what failed. A single text field and application picker accept plain language. The app can preselect its own context. When a report needs more detail, the text remains in place. A narrow sidebar gives direct access to the inbox and integrated applications.

Place the result and next action above the evidence. Show staff and developers the inspected code, read-only query and reproduction steps in the ticket. Keep role selection and approval commands off public screens. The source table lets the reporter check a CSV without reading code.

| Token or rule | Use |
| --- | --- |
| `--ink #212633` and `--text #394354` | Main headings and body text |
| `--paper #fff` and `--canvas #f7f8f8` | Page and navigation |
| `--blue #214ed7` and `--deep-blue #183ba4` | Primary actions, focus and navigation |
| `--green #136443`, `--amber #935010` and `--red #ae2c23` | Verified, waiting and failed states, each with a text label |
| Fira Sans and Fira Code Variable | Interface and technical evidence respectively |
| `--radius 7px` and 44 px controls | Common control shape and minimum tap height |

Use `portal/src/layout.css` and `portal/src/tickets.css` for implementation details. On compact screens use the menu dialog, retain focus on close and keep source fields readable at 320 CSS pixels. Let text wrap. Respect reduced motion and check keyboard access.

## Character and film

The supplied elephant carries the gold wrench. Eye, ear, arm, trunk, body and foot movement communicate attention, a check in progress and verified recovery. The shared browser artwork lives in `storefront/lib/tara-art.mjs`. Avoid celebratory gestures on unresolved incidents.

The films open with a reporter’s question. One comma connects the first complaint to the defect. The darker sequence follows the technical evidence for a separate, read-only application. Use [the shot plan](STORYLINES.md) and [film QA](launch/QA.md) for the exact cuts and review gates.

Sela uses its own product photography, warm colors, Plus Jakarta Sans and Instrument Serif. Its technical form points shopping questions to the store guide. The storefront does not present staff personas or integration settings.
