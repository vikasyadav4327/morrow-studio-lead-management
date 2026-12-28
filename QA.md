# Independent verification

## Original handoff

The supplied Morrow Studio V3 archive was safely extracted to separate review staging; ZIP SHA-256 `e6b9afaf61749dec51b3e8aefdbc9c8517a663f168de0fee1718baba1fd2177a`. The archive and existing approved project were preserved. Original handoff reported 12 API tests and 20 actual Linux Chromium checks (including calculated text contrast, keyboard navigation, service CTAs, two-tab stale write, mobile responsiveness and local-only requests). The original visual QA was reviewed; the full supplied Playwright suite was not rerun on Windows. A separate actual browser regression was executed instead.

## Independent final Windows QA

| Check | Result |
|---|---|
| API and SQLite suite (`python tests/test_api.py`) | 13/13 passed |
| Admin JS regressions (`node --test tests/admin_logic.test.cjs`) | 6/6 passed |
| JavaScript syntax | Both frontend scripts pass Node syntax check |
| Actual isolated headless Chrome | Full targeted workflow passes |
| Mobile layout | At 390 and 320 CSS pixels, document/body/client widths exactly equal viewport width on homepage/workspace; table scrolls within its own container |
| Desktop | 1440 viewport, 1425 client/document width with normal vertical scrollbar; no horizontal page overflow |
| Final rendered screenshots | Actual 390×1549 workspace and 1440×1206 desktop, visually inspected; no extra horizontal page area |

The backend tests used short-lived loopback servers and temporary SQLite databases. Initial six fictional records reconcile to New 2, In review 2, Consultation planned 1, Closed 1; service mix 3 Garden design, 2 Planting design, 1 Seasonal care. Independent Chrome filled the actual form to create record M-0007, used the search and stage filters, changed status to In review, saved a fictional note, and verified status/revision 2/history through the persisted API after reload. Actual counts became 7 total, 2 New, 3 In review, 1 Consultation planned, 1 Closed. No unexpected JavaScript exceptions or external page requests were observed.

API validation also rejected malformed JSON, duplicate keys, non-standard numeric constants, too-deep JSON, invalid email/character/enum/revision inputs, oversized bodies, foreign origins/hosts and private-file routes. Duplicate concurrent requests yielded one creation and one replay; conflicting stale updates yielded one accepted and one rejected change with no stale note written.

The Node VM regression suite executes the actual admin script with controlled DOM/network doubles, not a browser: search by name/email/ID/space and stage, literal HTML-shaped fields, conflict draft/reload state, late save or reload isolation when another inquiry opens, and queued refresh.

## Review corrections

- Kept table content and its action header inside a bounded horizontal scroller. The previous supplied mobile workspace full-page screenshot measured 670px for a 390px target. The final independent browser measured 390/320px document widths and preserved internal 700px table scrolling. Tightened the optional Playwright width assertion.
- Prevented a delayed save or reload response for a closed inquiry from overwriting another open inquiry's detail, and queued a refresh if one was already running. Deterministic race tests reproduce and verify the fix.
- Reject ambiguous, non-standard and deeply nested malformed JSON with controlled 400 responses, leaving the database unchanged.
- Reviewed actual supplied and final desktop/mobile, form and admin images, legible hierarchy and fictional-use disclosure. Original AI-generated landscape visualization and SVG provenance retained.

## Limits

Local loopback prototype; no production security claim. Host/origin checks, JSON limits, allow-listed files and CSP are useful local guardrails but not authentication or production CSRF/security controls. No actual user information, paid client, live lead, booking, quote, email or payment is represented. Device emulation does not substitute for physical-device testing, Safari/Firefox testing or a full accessibility audit.
