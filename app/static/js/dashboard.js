const newDocBtn = document.getElementById('new-doc');
const importInput = document.getElementById('import-input');
const importLabel = document.getElementById('import-label');
const logoutBtn = document.getElementById('logout');

newDocBtn.addEventListener('click', async () => {
  newDocBtn.disabled = true;
  newDocBtn.textContent = 'Creating…';
  try {
    const doc = await api('/api/documents', { method: 'POST', body: { title: 'Untitled document' } });
    window.location.href = `/documents/${doc.id}`;
  } catch (error) {
    toast(error.message, 'error');
    newDocBtn.disabled = false;
    newDocBtn.textContent = '＋ New document';
  }
});

importInput.addEventListener('change', async () => {
  const file = importInput.files?.[0];
  if (!file) return;

  const original = importLabel.textContent;
  importLabel.classList.add('is-busy');
  importLabel.textContent = 'Importing…';

  const body = new FormData();
  body.append('file', file);
  body.append('mode', 'new');

  try {
    const result = await api('/api/import', { method: 'POST', body });
    toast(`Imported “${result.document.title}”.`, 'success');
    window.location.href = `/documents/${result.document.id}`;
  } catch (error) {
    toast(error.message, 'error');
    importLabel.classList.remove('is-busy');
    importLabel.textContent = original;
    importInput.value = '';
  }
});

// Delete is owner-only in the API; the button only renders for owned documents.
document.querySelectorAll('.doc-delete').forEach((button) => {
  button.addEventListener('click', async (event) => {
    event.preventDefault();
    const { docId, docTitle } = button.dataset;
    if (!window.confirm(`Delete “${docTitle}”? This cannot be undone.`)) return;

    button.disabled = true;
    try {
      await api(`/api/documents/${docId}`, { method: 'DELETE' });
      document.querySelector(`.doc-card[data-doc-id="${docId}"]`)?.remove();
      toast(`Deleted “${docTitle}”.`, 'success');
      // Reload so counts and empty states stay accurate.
      setTimeout(() => window.location.reload(), 600);
    } catch (error) {
      toast(error.message, 'error');
      button.disabled = false;
    }
  });
});

logoutBtn.addEventListener('click', async () => {
  try {
    await api('/api/logout', { method: 'POST' });
  } finally {
    window.location.href = '/login';
  }
});
