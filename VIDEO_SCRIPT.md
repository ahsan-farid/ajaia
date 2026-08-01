# Walkthrough video script (target: 4:00)

**Before you hit record — set this up:**

1. Two browser windows side by side, or one normal + one **private/incognito** window
   (you need two sessions to demo sharing).
2. Window A: signed out, on the live URL's `/login` page.
3. Window B: private window, also on `/login`.
4. Have a `.docx` file ready on your desktop. Make it obviously formatted — a Heading 1,
   a bold word, and two bullet points — so the import visibly preserves structure. Name it
   something meaningful like `Q4 Notes.docx` (the title comes from the filename).
5. Close other tabs. Zoom the browser to ~110% so text is readable in the recording.
6. Warm up the app first — load the live URL once before recording so the first page load
   isn't a cold start.

**Tone:** you're walking a colleague through what you built and why. Do not read this
verbatim — the bolded lines are the points that must land; the rest is phrasing.

---

## 0:00 — 0:25 · Frame the scope decision first

*(On the login page.)*

> "This is Ajaia Docs, a lightweight collaborative document editor — Python, FastAPI,
> Postgres, deployed on Railway.
>
> **Before the demo, the decision that shaped everything: the brief asks for a
> Google-Docs-inspired editor, and real-time multiplayer editing could eat the entire
> timebox on its own. So I deliberately didn't build it.** Instead I went deep on two
> things: sharing that's actually enforced, and content that can't be corrupted. I'll
> show you both, and I'll be explicit about what I cut."

> "Login uses seeded accounts — three demo users, listed right on the sign-in page so a
> reviewer doesn't have to hunt for credentials."

*Click Alice's account to autofill, then Sign in.*

---

## 0:25 — 1:20 · Create, format, autosave, and prove persistence

*(Dashboard.)*

> "Documents I own, and documents shared with me — kept separate, because 'whose document
> is this' is the first thing you need to know."

*Click **New document**.*

> "New document. I'll rename it —"

*Click the title, type `Launch Plan`, press Enter.*

> "— and the title saves on blur."

*Type a line, then use the toolbar as you narrate.*

> "Formatting: headings, bold, italic, underline, and bulleted and numbered lists."

*Apply Heading 1 to a line, then on a new line: bold a word, italicise another, underline
another, then make a two-item bulleted list and a two-item numbered list. Keep it quick —
don't narrate every click.*

> "**Watch the indicator up here** — it goes from 'Unsaved changes' to 'Saving' to 'All
> changes saved'. Autosave is debounced, so it coalesces typing into one request instead
> of firing on every keystroke."

*Wait for "All changes saved", then press **⌘R / F5** to reload.*

> "**And this is the part that matters — refresh.** Everything comes back: the heading,
> the bold, the lists. Nothing is in browser memory; it's all in Postgres."

---

## 1:20 — 1:55 · File import

> "File upload. I made a product call here: instead of storing attachments, **an uploaded
> file becomes editable content** — which is what you actually want in a document editor.
> It also avoids needing object storage, so there's nothing for a reviewer to pay for."

*Click **Insert file**, choose your `.docx`.*

> "That's a Word document inserted at my cursor — and notice the heading, the bold text,
> and the bullets all survived. **It's not pasted as plain text.**"

> "Supported formats are `.txt`, `.md`, and `.docx`, up to 2 MB, and that's stated right
> in the UI. Anything else is rejected —"

*Try uploading a `.pdf`.*

> "— with a message that tells you what's actually supported."

---

## 1:55 — 2:50 · Sharing, and the access control behind it

*Click **Share**.*

> "Sharing. I own this, so I can add people by email."

*Type `bob@ajaia.test`, click Share.*

> "Bob now has access. **He can view and edit — but only I can delete this document or
> change who has access.** A collaborator can't quietly widen access to someone else's
> work."

*Switch to Window B, sign in as Bob.*

> "Here's Bob. The document shows up under **'Shared with me'**, with Alice's name on it,
> so it's clear it isn't his."

*Open it, click at the end, type ` — reviewed by Bob`.*

> "He edits it, it saves."

*Switch back to Window A, reload.*

> "And Alice sees his change. **Sequential collaboration works. Simultaneous editing does
> not — that's last-write-wins, and I'll come back to that.**"

*Open Share, click the ✕ next to Bob.*

> "Now I'll revoke access."

*Switch to Window B, reload the document.*

> "**And Bob's locked out immediately** — a real 403, not a hidden button. The permission
> check lives in one module that every single route goes through, which is the whole
> reason I trust it."

---

## 2:50 — 3:30 · Implementation decisions

*(Screen can stay on the app, or show the editor.)*

> "Three decisions worth calling out.
>
> **One: documents are stored as structured JSON, not HTML.** Quill will hand you HTML and
> storing it would've been less code — but this content gets rendered for everyone the
> document is shared with. If I stored HTML I'd need a sanitiser, and I'd be one bypass
> away from stored XSS in a multi-user app. Instead I store Quill's Delta format and
> validate it against an allowlist: text inserts only, and only formatting attributes my
> toolbar can actually produce. Text that looks like a script tag stays literal text —
> there's no sanitiser to bypass because there's no HTML in the pipeline.
>
> **Two: all access control is in one module.** No route compares owner IDs itself; they
> all go through loaders that combine 'does this exist' with 'may this user touch it'.
> Scattered authorisation is how leaks happen — one endpoint added later that forgets the
> check.
>
> **Three: Postgres only, no SQLite fallback.** Same database locally and in production,
> so nothing surprises me at deploy time. **The cost was real** — it meant my HTTP tests
> would need a live database, so the committed suite is 82 tests covering permissions,
> validation, import fidelity, and session security, all runnable with zero setup."

---

## 3:30 — 3:50 · What I deprioritised, and why

> "What I intentionally didn't build: **real-time collaboration, comments, version
> history, export, and granular sharing roles.** The brief listed those as optional
> stretch work and I took that seriously rather than half-finishing something impressive.
>
> **The one I'd fix first isn't on that list** — it's save conflicts. Autosave is
> last-write-wins, so two simultaneous editors can overwrite each other. Adding a version
> precondition on save is maybe thirty minutes and removes the only place this app can
> silently lose someone's work. That's better value than a CRDT I couldn't finish.
>
> After that: turning my manual end-to-end verification into committed integration tests."

---

## 3:50 — 4:00 · AI workflow

> "On AI: I used Claude Code for scaffolding, the `.docx` importer, and test breadth —
> it generated far more edge cases than I'd have listed under time pressure.
>
> **What I rejected matters more.** It suggested `mammoth` for Word parsing, which routes
> through HTML — exactly what I'd designed the pipeline to avoid, so I swapped it for
> `python-docx`. It used Pydantic's `EmailStr`, which rejects `.test` domains and broke my
> demo accounts; the easy fix was renaming the accounts, but the library was wrong for the
> context, so I replaced the library. And it talked me into a 'smarter' share dialog that
> introduced a real bug for the sake of one saved request — I reverted it.
>
> **The pattern: let it write the code, keep the decisions and the verification.** It's
> all in AI_WORKFLOW.md. Thanks for watching."

---

## If you're running long

Cut in this order — the first two are the least load-bearing:

1. The `.pdf` rejection demo (0:25 saved)
2. Undo/redo, and don't demo every single format — bold + heading + one list is enough
3. Trim the third implementation decision (Postgres-only) — the first two are stronger

## Do not cut

- The **refresh** that proves persistence
- Bob being **locked out after revoke**
- **Naming what you deprioritised** — the brief evaluates this explicitly
- The **rejected** AI suggestions, not just where AI helped
