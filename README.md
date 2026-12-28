# Morrow Studio | Landscape Website & Inquiry Workspace

A responsive service-business website and functional local lead-management workflow for a fictional landscape design studio. The project connects a polished editorial site, customer-style inquiry intake and a small operator workspace backed by Python and SQLite.

![Morrow Studio desktop website](screenshots/01-studio-desktop.png)

*Independent, AI-assisted portfolio concept. The garden visual is an original AI-generated design visualization, not a completed customer project. No real business, customer, lead or commercial result is represented.*

**[Open the live demo](https://morrow-studio-lead-management.onrender.com/)** · [Open the demo inquiry workspace](https://morrow-studio-lead-management.onrender.com/admin)

The live Render Free demo uses an actual Python/SQLite backend, with isolated, expiring fictional visitor sessions. The first visit after inactivity may take a minute to start. Sample records expire after 30 minutes and reset when the server restarts; do not enter personal information. No actual leads, appointments or outreach occur. The public HTTPS health, inquiry creation/update and two-session isolation were verified. See [hosted demo setup and safeguards](hosted/README.md). The original local workflow is unchanged.

## Business-oriented capabilities

- Distinct landscape-studio visual direction, responsive navigation and service-specific calls to action.
- Validated project brief form; fictional inquiries are saved transactionally into a local SQLite register.
- Operator dashboard with actual stage counts, service distribution, combined search/status filtering, inquiry detail and notes.
- Durable status changes, activity history, request idempotency and optimistic revision checks to prevent stale overwrites.
- Mobile workspace uses a bounded horizontally scrollable table, while the page itself fits 320px and 390px viewports.

![Actual final inquiry workspace with seven fictional records](screenshots/04-inquiry-workspace.png)

[Mobile site](screenshots/03-studio-mobile.png) · [Mobile workspace](screenshots/05-workspace-mobile.png) · [Inquiry form](screenshots/06-project-inquiry.png) · [Confirmation](screenshots/07-confirmation.png) · [Inquiry detail](screenshots/08-inquiry-detail.png)

## Run the local demonstration

Python 3.10+ and a modern browser; no application dependency installation, accounts, API keys, internet access or payment services required.

```bash
python app.py
```

- Studio: `http://127.0.0.1:8767/`
- Inquiry workspace: `http://127.0.0.1:8767/admin`

1. Choose a studio service and fill the project brief using fictional information and an email ending `@example.invalid`.
2. Save the inquiry. The workspace register and aggregate counts update from the actual database.
3. Open the record, move it to **In review**, write a fictional follow-up note, and save.
4. To see stale-write handling, open the same record in two tabs and save from one. The older tab receives a conflict and preserves the note draft until explicit reload.
5. Stop with Ctrl+C. Your **fictional local records** persist in `data/morrow.sqlite3` between runs. The database is generated at runtime and is not tracked. For a new empty database: `python app.py --db data/another.sqlite3 --empty`. The flag never deletes existing records. Use `--port 8768` if needed.

## Implementation

**Frontend:** semantic HTML, responsive CSS, original imagery and vector concept plan, accessible native form/dialog controls, JavaScript state, safe DOM text rendering and local-only requests.

**Backend:** Python standard-library HTTP handler bound to `127.0.0.1`, JSON endpoints and SQLite transactions with three tables (leads, activity events and initialization metadata). Unique request keys protect against duplicate submission; integer revisions prevent concurrent stale updates.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/leads` | Local records and actual aggregate counts |
| POST | `/api/leads` | Validated create; 201 new, 200 identical replay, 409 conflicting key |
| GET | `/api/leads/{id}` | Record and activity history |
| POST | `/api/leads/{id}` | Revision-checked stage and note update; 409 stale |

## Verification

On the reviewed Windows build:
- **13/13 API/storage tests** passed, including persistence, idempotency, concurrent writes, stale revisions, malformed input and host/origin/private-file protection.
- **6/6 Node logic tests** passed for search/status, safe rendering, conflict draft recovery, delayed dialog response isolation and queued refresh.
- An isolated actual headless Chrome run passed form creation, search/status controls, update and persistence, exact mobile viewport widths, bounded table scroll, desktop rendering, and no external page requests or JS exceptions. Final workspace screenshots were recaptured from this run.

```bash
python tests/test_api.py
node --test tests/admin_logic.test.cjs
```

For optional actual browser automation, set `CHROMIUM_PATH` to an installed Chromium/Chrome executable and, if needed, `PYTHON` to your Python executable; run `node tests/headless_workflow.cjs` (Node 22+). It uses an isolated temporary profile and local database, and refreshes the workspace screenshots. The separate supplied Playwright suite remains available with its optional dependencies. See [QA](QA.md) for evidence and limitations, and [asset provenance](ASSET_PROVENANCE.md).

**Scope:** local portfolio demo with synthetic records only. No authentication or authorization, real lead outreach, email/calendar integration, payments, public hosting or booking functionality. A production deployment would require authenticated administration, privacy/retention controls, rate limiting, server hardening and secure deployment. Do not expose the prototype to the network or enter real contact information.
