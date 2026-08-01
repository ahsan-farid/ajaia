# Submission

**Project:** Ajaia Docs — a lightweight collaborative document editor
**Stack:** Python 3.12 · FastAPI · Jinja2 · Quill 2 · PostgreSQL · deployed on Railway

---

## Links

| | |
| --- | --- |
| **Live app** | `<PASTE RAILWAY URL>` |
| **Walkthrough video** | see `VIDEO_URL.txt` |

## Test accounts

All three accounts use the password **`password123`**. They are listed on the sign-in
page and clicking one fills the form.

| Email | Name | Why it's useful |
| --- | --- | --- |
| `alice@ajaia.test` | Alice Chen | Owns the sample document, already shared with Bob |
| `bob@ajaia.test` | Bob Patel | Has a document shared *with* him — shows the collaborator view |
| `carol@ajaia.test` | Carol Nwosu | Nothing shared with her — shows that access control denies |

**Fastest way to review sharing:** sign in as Alice in one window and Bob in another
(a private window works). Share from Alice; it appears under Bob's "Shared with me".

---

## What's included

| File / directory | Contents |
| --- | --- |
| `README.md` | Setup, run instructions, demo accounts, supported file types, known limitations |
| `ARCHITECTURE.md` | What I prioritised and why, key technical decisions, tradeoffs, what's next |
| `AI_WORKFLOW.md` | AI tools used, where they helped, what I rejected, how I verified |
| `SUBMISSION.md` | This file |
| `VIDEO_SCRIPT.md` | Timestamped script used for the walkthrough recording |
| `VIDEO_URL.txt` | Walkthrough video link |
| `app/` | Application source (API, pages, templates, CSS/JS) |
| `tests/` | 82 pytest tests — no database or network required |
| `seed.py` | Schema creation + demo data (idempotent) |
| `requirements.txt`, `pyproject.toml`, `.python-version` | Dependencies and config |
| `Procfile`, `railway.json` | Deployment configuration |
| `.env.example` | Documented environment variables |
| `run.sh` | Local dev server |

---

## What is working

Verified end to end against the running application.

**Document creation and editing**
- Create, rename (click the title), open, and delete (owner only)
- Bold, italic, underline; Heading 1/2/3 and normal text; bulleted and numbered lists
  with indent/outdent; undo/redo; keyboard shortcuts
- Debounced autosave with a live indicator (`Unsaved changes` → `Saving…` → `All changes saved`)
- **Content and formatting persist across refresh** — the same document reopens exactly as left

**File upload**
- `.txt`, `.md`, `.docx` up to 2 MB; the limit and format list are shown in the UI beside
  both upload controls
- Two flows: dashboard **Import file** creates a new document (titled from the filename);
  editor **Insert file** inserts content at the cursor
- Formatting survives import: headings, bold/italic/underline, bulleted and numbered
  lists including one nesting level
- Rejections all produce a clear message: wrong type (`.pdf`), over 2 MB, empty file,
  corrupt `.docx`, no extension, and `payload.docx.pdf` (treated as PDF)

**Sharing**
- Every document has an owner; the owner shares by email and can revoke
- Dashboard separates **My documents** and **Shared with me**, with owner attribution
- Shared users can view and edit; **only the owner** can delete or manage access
- Enforced server-side on every route — a collaborator cannot delete or re-share, and a
  non-shared user gets 403 on both the API and the page
- Revoking access takes effect immediately
- Specific errors for unknown email, self-share, and duplicate share

**Persistence** — PostgreSQL; content stored as validated Quill Delta JSON in `jsonb`.

**Quality** — Input validation on every endpoint; uniform JSON error envelope for the API
and friendly HTML error pages for page routes; no stack traces reach the browser; 82
automated tests; `/health` endpoint.

---

## What is incomplete

Stated plainly rather than left for a reviewer to discover.

1. **No committed HTTP integration tests.** The full lifecycle (login → create → share →
   collaborator edits → owner sees change → unshare → 403) and the entire upload rejection
   matrix were verified by scripted runs against the live app and passed — but those
   scripts are not committed as automated tests, because Postgres-only storage would make
   `pytest` fail for anyone without a database configured. The committed 82 tests cover
   permissions, content validation, import fidelity, and security primitives, and run with
   zero setup. **This is the most significant gap.**

2. **Not real-time.** Two people editing the *same document at the same time* will
   overwrite each other — autosave is last-write-wins. Sequential collaboration works
   correctly. Real-time editing was optional stretch work and would not have fit the
   timebox honestly.

3. **Sharing is binary.** Shared means view + edit; there is no read-only role.
   Role-based permissions were listed as optional stretch work.

4. **Not built (all optional stretch items):** real-time collaboration indicators,
   comments/suggestion mode, version history, PDF/Markdown export.

5. **Text only.** Images and embeds are rejected by the content validator rather than
   stored unvalidated. Tables and footnotes in `.docx` files are dropped rather than
   mangled.

6. **No rate limiting on login**, and no password reset — a consequence of using seeded
   accounts instead of real user registration.

---

## What I would build next, with another 2–4 hours

In priority order:

1. **HTTP integration tests** against a throwaway schema, skipping cleanly when no
   `DATABASE_URL` is set — automating the verification I did by hand.
2. **Save conflict detection.** An `updated_at` precondition on `PATCH` plus a "this
   document changed elsewhere" prompt. This closes the only place the app can silently
   lose work, and is a much better use of the time than a full CRDT.
3. **Alembic migrations**, before the schema has to change with real data in it.
4. **A read-only sharing role.** The data model already has a row per share, so this is a
   `role` column and one branch in `can_write`.
5. **Rate limiting on login.**

---

## Reviewer notes

- Sharing needs two accounts to demonstrate. Two browser windows (one private) is fastest.
- `pytest` needs no database, network, or Docker: `.venv/bin/python -m pytest`.
- The app auto-creates its schema and demo data on first boot, so the deployed URL is
  ready to use with no setup step.
