# AI workflow note

## Tools used

- **Claude Code** (Anthropic's CLI/IDE agent) — the primary tool. Used for planning,
  writing the application code, generating the test suite, and driving verification
  scripts against the running app.
- **Claude (chat)** — for thinking through the scoping decision before any code existed:
  what to build deeply vs. cut, and how to justify it.

Everything else was ordinary tooling: `pytest`, `curl`, `uvicorn`, the browser, and
Postgres.

## Where AI materially sped things up

**Scaffolding and boilerplate — the biggest win.** Router wiring, SQLAlchemy models,
Jinja templates, and the CSS were largely AI-generated and needed little correction.
This is mechanical code where the patterns are well established; hand-writing it would
have consumed a large share of the timebox for no additional insight.

**The `.docx` importer.** Mapping Word's paragraph styles (`Heading 1`, `List Bullet 2`)
and per-run formatting onto Quill's Delta model is fiddly work that requires knowing two
libraries' conventions. AI produced a working first pass quickly. It got the hard part
right that I would likely have got wrong on the first try: in Quill's model, block
formatting belongs on the **newline that ends a line**, not on the text itself. That
single detail would have cost real debugging time.

**Test breadth.** Once I specified what mattered — permission matrix, content validation,
import fidelity — AI generated far more edge cases than I would have enumerated under
time pressure. `payload.docx.pdf` being treated as a PDF, `attributes: {}` needing
normalisation, and a payload-swapped session cookie are all cases I would probably have
missed.

**Verification scripting.** I had AI write throwaway scripts that exercised the whole
API lifecycle — three users, share, edit, unshare, revocation, plus every upload
rejection path. Writing those by hand would have been slow enough that I would have
skipped them and clicked through manually instead. That would have been worse testing.

## What I changed or rejected

**Rejected: `mammoth` for `.docx` parsing.** The initial approach converted `.docx` →
HTML → Delta. I rejected it because it makes fidelity worse (two lossy conversions) and
because it drags HTML into a pipeline I had specifically designed to be HTML-free.
Switched to `python-docx`, which exposes styles and run formatting directly.

**Rejected: `pydantic`'s `EmailStr`.** It looked like the obvious choice and it worked in
generated code, but it failed at runtime: the `email-validator` package rejects reserved
TLDs, and my demo accounts use `.test` — which is precisely the domain RFC 2606 reserves
for this purpose. The path of least resistance was to rename the accounts to
`@example.com`. I declined: the library was wrong for the context, not the accounts. I
replaced it with a small local validator and removed the dependency, with a comment
explaining why so the next person doesn't "fix" it back.

**Rejected: an over-engineered share dialog.** Mid-build I had AI restructure the share
dialog to hold its collaborator list in memory and mutate it locally instead of
re-fetching, as an optimisation. It introduced a temporal-dead-zone bug (`let state`
declared below the function that read it) and made the code harder to follow for a
saving of one HTTP request. I reverted it entirely and kept the simple re-fetch. This is
the clearest case in the project of AI producing plausible, more "sophisticated" code
that was worse — and of me letting it, briefly, because it sounded like an improvement.

**Rewrote: all error messages.** Generated handlers produced things like
`{"detail": "Not found"}`. I rewrote them to be specific and actionable —
`No account found for ghost@ajaia.test. Try one of the seeded users listed on the sign-in
page.` This is product judgment that the model does not supply unprompted, and in a
sharing flow it is the difference between a reviewer understanding the feature and
assuming it's broken.

**Wrote myself: the scoping decision and this project's priorities.** What to build
deeply, what to cut, and the reasoning in ARCHITECTURE.md are mine. AI is useful for
enumerating options; deciding that sharing correctness deserves the depth and that
real-time collaboration is a trap in a 5-hour build is the actual judgment the exercise
is testing.

## How I verified correctness

I did not trust generated code because it looked right. Every layer was checked against
running software:

1. **Automated tests (82, no database needed)** for the logic where bugs are expensive:
   the permission matrix, content validation, import fidelity, and password/session
   handling.
2. **Scripted end-to-end runs against the live app** with three real user sessions:
   before-sharing denials (403 on read/write/delete/share-list), sharing, the
   collaborator editing and the owner seeing the change, owner-only delete, a
   collaborator being unable to re-share, unsharing restoring the 403, and a third user
   never gaining access. Plus every upload rejection: PDF, oversize, empty, corrupt
   `.docx`, missing extension, and the `.docx.pdf` double-extension case.
3. **Negative security checks:** a tampered session cookie returns 401 rather than 500;
   an unauthorised API request returns a clean JSON error with no stack trace; an
   unauthorised page request renders a friendly "No access" page.
4. **Browser checks** for the JavaScript layer — formatting applied through the toolbar,
   autosave reaching "All changes saved", content and formatting surviving a refresh,
   undo/redo, insert-at-cursor, and import from the dashboard.

**One bug this caught that testing the API alone would have missed:** the browser served
a cached `GET` after a mutation, so re-reading a collection immediately after changing it
returned pre-mutation data. The API was correct at every step; only the rendered UI was
stale. Fixed with `cache: 'no-store'` on client requests plus a `Cache-Control` header on
API responses, so correctness doesn't depend on client code alone.

**Where verification is incomplete, and I am saying so rather than papering over it:**
the end-to-end runs in (2) and (3) were scripted and passed, but they are *not* committed
as automated tests — they needed a live database, and I chose to keep `pytest` runnable
with zero setup. ARCHITECTURE.md lists converting them into gated integration tests as
the first thing I would do next.

## The honest summary

AI removed most of the mechanical cost of this build — scaffolding, boilerplate, test
enumeration, and throwaway verification scripts — which is what made a working deployed
app with 82 tests feasible in the timebox. It was reliably weakest at exactly the things
that get you hired: product judgment about scope, error copy a real user can act on, and
knowing when a "better" implementation is actually worse. It also produced two confidently
wrong choices (`mammoth`, `EmailStr`) that only running the code exposed.

The pattern that worked: let the model write the code, and keep the decisions and the
verification. Every claim in these documents is backed by something I ran.
