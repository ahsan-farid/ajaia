# Architecture note

## The scoping decision

The brief asks for a Google-Docs-inspired editor and explicitly rewards depth over
breadth. "Collaborative document editor" contains one feature that could consume the
entire timebox on its own — real-time multiplayer editing — and several that are shallow
but visible. So the first decision was where the depth goes.

**I chose to go deep on sharing correctness and content integrity, and to make the
editing experience solid but conventional.**

The reasoning: in a document product, the bug that matters is the one where someone sees
a document they should not, or where a save silently loses formatting. Those are trust
failures. A missing font-size dropdown is an inconvenience. So the effort went into a
single enforced permission path, a validated content format, and proving both with tests
— rather than into more toolbar buttons or a CRDT I could only half-finish.

**What I explicitly did not build:** real-time collaboration, presence indicators,
comments, suggestion mode, version history, PDF/Markdown export, and granular
role-based permissions. The brief lists these as optional stretch work, and I treated
that as a real instruction rather than a hint. Each is called out in the README's
limitations section so a reviewer never has to guess whether something is missing or
broken.

## Stack, and why

**FastAPI + Jinja2 + Quill (CDN), Postgres, no Node build step.**

| Choice | Why | What I gave up |
| --- | --- | --- |
| FastAPI serving both the API and server-rendered pages | One deployable service, no CORS, no separate frontend host. Deployment is a `Procfile`. | A cleaner client/server split; a SPA would be nicer if this grew a mobile client. |
| Jinja2 + vanilla JS, no React | Zero build tooling. The whole UI is ~400 lines of CSS and four small JS files. React plus a bundler would have cost setup time and produced no better result at this size. | Component reuse, and richer client state if the UI grew. |
| Quill 2 from CDN | Mature editor with the exact formats the brief asks for, and — critically — a **structured document model** rather than HTML. | Some control over editor internals. |
| Postgres only | Dev/prod parity. Same engine locally and on Railway, so no dialect surprises at deploy time. | Local setup needs a database URL; SQLite would have run with zero config. |
| SQLAlchemy without Alembic | Three tables and a fixed schema. `create_all()` on boot keeps deployment to one step. | Real migrations. **This is the first thing I would add** if the schema had to change after data existed. |
| Hand-rolled auth (`scrypt` + signed cookie) | Three seeded accounts. An auth framework would have been more configuration surface than the feature needed. | Password reset, OAuth, rate limiting. |

## Two decisions worth explaining

### 1. Documents are stored as structured Delta, never HTML

Quill can hand you HTML, and storing it would have been less code. I store its **Delta**
JSON instead:

```json
{"ops": [{"insert": "Title"}, {"insert": "\n", "attributes": {"header": 1}}]}
```

This matters because document content is untrusted input that gets rendered for
**everyone the document is shared with**. If I stored HTML, I would need an HTML
sanitiser on the way in and would be one sanitiser bypass away from stored XSS in a
multi-user product.

With Delta, `app/schemas.py:validate_delta` checks content against an allowlist: every
op must be a text insert, and every formatting attribute must be one the toolbar can
actually produce, with a type-checked value. Text like `</script><img onerror=...>` is
just characters — it can never become markup. There is no sanitiser to bypass because
there is no HTML in the pipeline.

The same validator gates browser saves *and* file imports, so there is exactly one way
content enters the database.

### 2. All access control lives in one module

`app/permissions.py` holds the entire rule set — `can_read`, `can_write`, `can_delete`,
`can_manage_shares` — and `app/services.py` wraps it in four loaders
(`load_document_for_read/write/delete/sharing`) that combine "does it exist" (404) with
"may this user touch it" (403).

Every route uses those loaders. No handler compares `owner_id` itself. The reason is
that scattered authorization is how leaks happen: one endpoint added later that forgets
the check. Here, a new endpoint has to go through a loader to get a document at all, and
the permission functions take plain objects so the rules are unit-tested directly
without a database.

The model is intentionally small:

| | read | write | delete | manage sharing |
| --- | --- | --- | --- | --- |
| Owner | ✅ | ✅ | ✅ | ✅ |
| Shared with | ✅ | ✅ | ❌ | ❌ |
| Everyone else | ❌ | ❌ | ❌ | ❌ |

Collaborators can edit but cannot delete or re-share. Losing a document to someone
else's click, or having access widened without the owner knowing, both seemed worse than
the inconvenience of asking the owner.

## File import: content, not attachments

The brief allowed either interpretation. I chose **import as content** — a file becomes
an editable document, or gets inserted into one — over attachment storage, because
attachments would need object storage (S3/R2), which means credentials, a bill, and a
second failure mode. Import keeps the feature inside Postgres and directly serves the
product's purpose: getting existing writing into the editor.

All three formats funnel through one converter. `.txt`, `.md` (via `mistune`'s AST), and
`.docx` (via `python-docx`) each produce a list of `Block` objects, and one function
turns blocks into Delta. That means formatting semantics live in one place instead of
three parallel converters that drift.

I rejected `mammoth` for `.docx`, which was my first instinct: it converts to HTML, so I
would have had to parse HTML back into Delta — losing fidelity and reintroducing exactly
the HTML-handling problem decision (1) avoids. `python-docx` exposes paragraph styles and
per-run bold/italic/underline directly, which map onto Delta attributes cleanly.

## Testing

82 tests, ~2 seconds, **no database or network required**.

The suite is deliberately scoped to the logic where a bug is expensive and the behaviour
is subtle:

- `test_permissions.py` — the full access matrix, including that a collaborator cannot
  delete or re-share, and that a document loaded without its shares does not grant access
- `test_delta_schema.py` — content validation: unknown attributes, invalid heading levels,
  embeds, oversized payloads, and that markup-like text stays literal text
- `test_importers.py` — import *fidelity*, not just "text came through": headings, inline
  formatting, and nested lists survive; `payload.docx.pdf` is treated as a PDF and
  rejected; every import produces a Delta that passes the API validator
- `test_security.py` — salted hashes, constant-time comparison, and that tampered or
  payload-swapped session cookies are rejected

**Deliberate tradeoff:** there are no HTTP-level integration tests. Postgres-only storage
means they would require a live database, so `pytest` would fail for a reviewer who
hasn't set one up. I verified the HTTP layer differently — by scripted end-to-end runs
against the running app covering the full lifecycle (login → create → share → collaborator
edits → owner sees the edit → unshare → 403), the import matrix (each format plus PDF,
oversize, empty, corrupt, and bad-extension rejections), and page rendering and
redirects. Those checks passed, but they are not committed as automated tests. With more
time I would add them behind a `DATABASE_URL`-gated fixture that skips cleanly when
absent.

## What I would do with another 2–4 hours

In priority order:

1. **HTTP integration tests** against a throwaway schema, gated so they skip without a
   database. The manual verification I did should be automated.
2. **Save conflict detection.** Autosave is last-write-wins. Adding an `updated_at`
   precondition to `PATCH` and showing "this document changed elsewhere" would remove
   the one place the app can silently lose work.
3. **Alembic**, before the schema needs to change with real data in it.
4. **A read-only sharing role.** The data model already has a `Share` row per person, so
   this is a `role` column plus a branch in `can_write` — the honest reason it is absent
   is that the brief listed it as stretch work.
5. **Rate limiting on login**, which is the one genuinely missing piece of hardening.

## Honest assessment

The parts I would defend in review: the permission funnel, the Delta-over-HTML decision
and the validator that follows from it, the single import path, and the fact that error
messages are specific enough to act on (`No account found for ghost@ajaia.test`, not
"Bad request").

The weakest point is the absence of committed integration tests. It is a real gap, and it
came from choosing Postgres-only storage — which bought dev/prod parity and cost me
frictionless test fixtures. I would take the same decision again for a deployed demo, but
I would spend the next hour closing the gap it created.
