/* Editor: Quill + debounced autosave + title rename + file insert.
 *
 * Autosave contract:
 *   - a content change schedules a PATCH 800ms later (coalescing rapid typing)
 *   - the indicator moves Unsaved -> Saving -> Saved, or shows a retryable error
 *   - saves are serialised: if one is in flight, the next is queued rather than raced,
 *     so two overlapping PATCHes can never land out of order
 *   - a pending save is flushed on tab close via visibilitychange
 */

const statusEl = document.getElementById('save-status');
const titleInput = document.getElementById('doc-title');
const insertInput = document.getElementById('insert-input');

const quill = new Quill('#editor', {
  theme: 'snow',
  modules: {
    toolbar: '#toolbar',
    history: { delay: 500, maxStack: 200, userOnly: true },
  },
  placeholder: 'Start writing…',
  formats: ['bold', 'italic', 'underline', 'header', 'list', 'indent'],
});

// Load persisted content. setContents with 'silent' avoids marking the doc dirty.
if (window.DOC.content?.ops?.length) {
  quill.setContents(window.DOC.content.ops, 'silent');
}
quill.history.clear();

document.getElementById('undo').addEventListener('click', () => quill.history.undo());
document.getElementById('redo').addEventListener('click', () => quill.history.redo());

// --------------------------------------------------------------------- save status

function setStatus(state, text) {
  statusEl.dataset.state = state;
  statusEl.textContent = text;
}

// --------------------------------------------------------------------- autosave

let saving = false;
let queued = false;

async function saveContent() {
  if (saving) {
    queued = true;
    return;
  }
  saving = true;
  setStatus('saving', 'Saving…');

  const snapshot = quill.getContents();

  try {
    await api(`/api/documents/${window.DOC.id}`, {
      method: 'PATCH',
      body: { content: { ops: snapshot.ops } },
    });
    setStatus('saved', 'All changes saved');
  } catch (error) {
    if (error.status === 403) {
      // Access was revoked while the document was open.
      setStatus('error', 'You no longer have access');
      quill.disable();
      toast('Your access to this document was removed.', 'error');
      return;
    }
    setStatus('error', 'Could not save — will retry');
    toast(error.message, 'error');
    queued = true; // retry on the next debounce tick
  } finally {
    saving = false;
    if (queued) {
      queued = false;
      setTimeout(saveContent, 1200);
    }
  }
}

const scheduleSave = debounce(saveContent, 800);

quill.on('text-change', (_delta, _old, source) => {
  if (source !== 'user') return;
  setStatus('unsaved', 'Unsaved changes');
  scheduleSave();
});

// Don't lose the last keystrokes when the tab is hidden or closed.
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden' && statusEl.dataset.state === 'unsaved') {
    scheduleSave.flush();
  }
});

window.addEventListener('beforeunload', (event) => {
  if (statusEl.dataset.state === 'unsaved' || statusEl.dataset.state === 'saving') {
    event.preventDefault();
    event.returnValue = '';
  }
});

// --------------------------------------------------------------------- title rename

let lastTitle = window.DOC.title;

async function saveTitle() {
  const next = titleInput.value.trim();

  if (!next) {
    titleInput.value = lastTitle; // never allow an empty title
    return;
  }
  if (next === lastTitle) return;

  setStatus('saving', 'Saving…');
  try {
    const updated = await api(`/api/documents/${window.DOC.id}`, {
      method: 'PATCH',
      body: { title: next },
    });
    lastTitle = updated.title;
    titleInput.value = updated.title;
    document.title = `${updated.title} · Ajaia Docs`;
    const shareTitle = document.getElementById('share-doc-title');
    if (shareTitle) shareTitle.textContent = updated.title;
    setStatus('saved', 'All changes saved');
  } catch (error) {
    titleInput.value = lastTitle;
    setStatus('error', 'Could not rename');
    toast(error.message, 'error');
  }
}

titleInput.addEventListener('blur', saveTitle);
titleInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    titleInput.blur();
  }
  if (event.key === 'Escape') {
    titleInput.value = lastTitle;
    titleInput.blur();
  }
});

// --------------------------------------------------------------------- insert file

insertInput.addEventListener('change', async () => {
  const file = insertInput.files?.[0];
  if (!file) return;

  const body = new FormData();
  body.append('file', file);
  body.append('mode', 'insert');

  setStatus('saving', `Importing ${file.name}…`);

  try {
    const result = await api('/api/import', { method: 'POST', body });
    const range = quill.getSelection(true);
    const index = range ? range.index : quill.getLength() - 1;

    // updateContents at the cursor keeps the user's existing content intact.
    const Delta = Quill.import('delta');
    const insertDelta = new Delta();
    if (index > 0) insertDelta.retain(index);
    result.content.ops.forEach((op) => insertDelta.push(op));
    quill.updateContents(insertDelta, 'user');

    quill.setSelection(index + 1, 0);
    toast(`Inserted content from ${result.filename}.`, 'success');
    scheduleSave.flush();
  } catch (error) {
    setStatus('unsaved', 'Unsaved changes');
    toast(error.message, 'error');
  } finally {
    insertInput.value = '';
  }
});
