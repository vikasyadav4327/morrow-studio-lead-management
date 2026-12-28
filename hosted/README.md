# Hosted Morrow demo (Render Free)

This is a separate public demonstration of the fictional Morrow Studio's service website and inquiry workflow. The server uses the same independently tested transactional Python/SQLite Store as the original local application. It does not act as a real lead collection service or production admin. No actual names, emails, contact messages, or free-text brief/note data are accepted: the public form offers only predetermined fictional choices. Search text stays in the browser.

## Deploy without a paid tier

Create a Render **Web Service** from this repository. Select **Free**, Python runtime, build command `python -m py_compile app.py hosted/server.py`, start command `python hosted/server.py`, health check `/healthz`. The included `render.yaml` describes the same service without a persistent disk. Render sets `PORT` and `RENDER_EXTERNAL_HOSTNAME`; if necessary set `MORROW_PUBLIC_HOST` to the exact assigned lowercase `*.onrender.com` hostname. No secrets, credentials, external service or payment processing is required. Do not configure a paid disk or plan. Free service availability, sleep and limits are platform-dependent. The deployment itself was not performed as part of this package review.

The public process binds 0.0.0.0 at the platform-provided port. Requests require the exact configured hostname and HTTPS as terminated by Render; mutations require the matching HTTPS Origin. The shared application is not changed; continue using `python app.py` for the original loopback-only workflow.

## What the hosted demo does

- Every visitor gets an isolated, temporary SQLite database, initialized with six fictional records. A cryptographically random cookie is HttpOnly, Secure and SameSite=Strict. No visitor sees another visitor's new record or revisions. A visitor's own synthetic admin area is intentionally available without a login because no real business data exists.
- Session lifetime is 30 minutes from creation. Expired records are inaccessible and are reclaimed on later session access. Free-server restart/redeploy clears all records; this is intentionally ephemeral. Reload the website after expiry to start a fresh synthetic session.
- At most 100 active sessions, 25 new sessions/minute, 180 API requests/minute/session, 35 updates/minute/session, 30 total fictional inquiries/session, 20 revisions/inquiry, 2 KiB body limit, and 24 concurrent connections. Platform-level abuse resistance is not guaranteed; this is not a production service or an authentication system.
- Real submissions, actual appointments, emails, quotes, payment or outreach, production data integration and persistent storage are out of scope.

## Verify locally (no public listener)

`python hosted/server.py --local-test --port 8767` opens a loopback-only HTTP test listener; the production path requires configured Render HTTPS/host and Secure cookies. Visit http://127.0.0.1:8767/ then Studio workspace. Refresh persists your sample within the test session.

`python hosted/test_hosted.py` exercises two isolated cookies, independent session records and revisions, missing/forged cookie, incorrect host, TLS proxy header, Origin, cross-site request, malformed and oversized JSON, no source exposure, fixed sample data, expiry and write caps. Actual isolated Chrome workflow: set CHROMIUM_PATH and PYTHON to the installed executables, then `node hosted/browser-test.cjs`. Both pages passed 320 px, 390 px, and 1440 px widths; real creation/edit/search/reload passed; no JS exception or external page request. Tests simulate the platform TLS proxy headers locally, not an actual Render deployment.

## Integration

Add only `hosted/` source files, `render.yaml` (root) to the existing reviewed source repository. The staged copy of app.py and assets are unchanged originals used for verification. Exclude `__pycache__`, runtime SQLite files and local settings. The demo images are from the existing project and retain the source provenance disclosures.
