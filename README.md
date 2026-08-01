# Ajaia Docs

A lightweight collaborative document editor — create, format, import, and share
documents. Built as a timeboxed take-home exercise (see [ARCHITECTURE.md](ARCHITECTURE.md)
for what was prioritised and what was deliberately cut).

**Live app:** _see [SUBMISSION.md](SUBMISSION.md) for the deployed URL_

---

## Demo accounts

All three accounts share the same password. They are listed on the sign-in page, and
clicking one fills the form.

| Email | Name | Password |
| --- | --- | --- |
| `alice@ajaia.test` | Alice Chen | `password123` |
| `bob@ajaia.test` | Bob Patel | `password123` |
| `carol@ajaia.test` | Carol Nwosu | `password123` |

Alice owns a sample document (“Q3 Product Review”) that is already shared with Bob, so
the sharing behaviour is visible immediately. Carol has nothing shared with her, which
makes her useful for confirming that access control actually denies.

**To see sharing end to end:** sign in as Alice in one browser window and Bob in
another (or use a private window), share a document from Alice, and watch it appear
under Bob’s “Shared with me”.

---

## What it does

**Documents**
- Create, rename (click the title), open, and delete (owner only)
- Autosave with a live status indicator (`Unsaved changes` → `Saving…` → `All changes saved`)
- Content and formatting survive refresh

**Formatting**
- Bold, italic, underline
- Heading 1 / 2 / 3 and normal text
- Bulleted and numbered lists, with indent/outdent
- Undo/redo, and the usual keyboard shortcuts (⌘B, ⌘I, ⌘U, ⌘Z)

**File import**
- **Supported formats: `.txt`, `.md`, `.docx` — maximum 2 MB.** Anything else is
  rejected with a clear message. This limit is stated in the UI next to both upload
  controls.
- Two entry points: **Import file** on the dashboard creates a new document; **Insert
  file** in the editor inserts the file's content at the cursor of the open document.
- Formatting is preserved on import: headings, bold/italic/underline, and
  bulleted/numbered lists (including one level of nesting).

**Sharing**
- Every document has an owner
- The owner shares by email with any registered user, and can revoke access
- The dashboard separates **My documents** from **Shared with me**, with the owner’s
  name shown on shared documents
- Shared access means **view and edit**. Only the owner can delete a document or change
  who has access. (Read-only/viewer roles were out of scope — see ARCHITECTURE.md.)

---

## Run it locally

**Requirements:** Python 3.11+ and a Postgres database. There is no Node build step and
no Docker requirement.

```bash
# 1. Create a virtual environment and install dependencies
uv venv && uv pip install -r requirements.txt
#    (no uv? use:  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)

# 2. Configure the environment
cp .env.example .env
#    then edit .env — see "Environment variables" below

# 3. Create the tables and demo data (idempotent, safe to re-run)
.venv/bin/python seed.py

# 4. Start the server
./run.sh                    # http://127.0.0.1:8000
```

Then open <http://127.0.0.1:8000> and sign in with one of the demo accounts.

### Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_PUBLIC_URL` | one of these | Postgres URL reachable from your machine. On Railway this is on the Postgres service’s **Variables** tab. Checked first. |
| `DATABASE_URL` | one of these | Postgres URL. On Railway, set it to `${{Postgres.DATABASE_URL}}` so traffic stays on the internal network. Used if `DATABASE_PUBLIC_URL` is absent. |
| `SESSION_SECRET` | yes | Signs session cookies. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. |
| `ENV` | no | `local` (default) or `production`. In production the session cookie is marked `Secure`. |
| `MAX_UPLOAD_BYTES` | no | Upload size limit, default `2097152` (2 MB). |

Railway publishes both URLs because `DATABASE_URL` points at an internal hostname that
only resolves inside their network. Preferring `DATABASE_PUBLIC_URL` locally is what lets
the same code run in both places without a code change.

### Run the tests

```bash
.venv/bin/python -m pytest
```

82 tests, roughly two seconds, **no database or network required** — they cover the
import pipeline, content validation, the permission matrix, and password/session
handling. See [ARCHITECTURE.md](ARCHITECTURE.md#testing) for why the suite is scoped
this way.

---

## Deploy to Railway

The repo ships a `Procfile`, `railway.json`, and `.python-version`, so Railway builds it
with Nixpacks and no extra configuration.

1. Push this code to a GitHub repository.
2. In Railway: **New Project → Deploy from GitHub repo** and pick it.
3. Add a database: **New → Database → Add PostgreSQL**.
4. On the **app service → Variables**, add:
   - `DATABASE_URL` = `${{Postgres.DATABASE_URL}}`  ← type the `${{...}}` reference, not a literal URL
   - `SESSION_SECRET` = a long random string
   - `ENV` = `production`
5. On **Settings → Networking**, click **Generate Domain**.

The start command runs `seed.py` before the server, so the schema and demo accounts are
created on first boot. Because seeding is idempotent, later deploys leave existing
documents untouched.

Health check: `GET /health` returns `{"status":"ok"}` and verifies the database
connection.

---

## Project layout

```
app/
  main.py          FastAPI app, error handlers, middleware
  config.py        environment settings and validation
  db.py            engine and session management
  models.py        User, Document, Share
  schemas.py       request validation + Quill Delta allowlist
  security.py      password hashing, signed session cookies
  permissions.py   who can read/write/delete/share  ← single source of truth
  services.py      document lookups that combine 404 and 403 checks
  importers.py     .txt / .md / .docx → Quill Delta
  routers/         auth, documents, shares, imports, pages
  templates/       Jinja2 pages
  static/          CSS and vanilla JS
tests/             pytest suite (no database needed)
seed.py            schema creation + demo data
```

## Known limitations

These are deliberate scope decisions, not oversights. [ARCHITECTURE.md](ARCHITECTURE.md)
explains the reasoning and what would come next.

- **Not real-time.** Two people editing the same document simultaneously will
  overwrite each other — the last save wins. Sequential collaboration (Alice edits, Bob
  opens it later) works correctly.
- **No version history**, comments, or export.
- **Sharing is binary** (view+edit); there is no read-only role.
- **Text only** — images and embeds are rejected by the content validator.
- Import covers common formatting. Tables, footnotes, and images in `.docx` files are
  dropped rather than mangled.
