/* Share dialog: list, grant, and revoke access. Owner-only (this file is not loaded
 * for collaborators, and the API rejects them regardless). */

const modal = document.getElementById('share-modal');
const openBtn = document.getElementById('share-open');
const form = document.getElementById('share-form');
const emailInput = document.getElementById('share-email');
const submitBtn = document.getElementById('share-submit');
const errorBox = document.getElementById('share-error');
const list = document.getElementById('share-list');

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

function renderShares(data) {
  list.innerHTML = '';

  const owner = document.createElement('li');
  owner.className = 'share-item';
  owner.innerHTML = `
    <span class="avatar">${escapeHtml(data.owner.name[0])}</span>
    <span class="share-item-meta">
      <span class="share-item-name">${escapeHtml(data.owner.name)}</span>
      <span class="share-item-email">${escapeHtml(data.owner.email)}</span>
    </span>
    <span class="badge">Owner</span>`;
  list.appendChild(owner);

  if (!data.shares.length) {
    const empty = document.createElement('li');
    empty.className = 'share-empty muted';
    empty.textContent = 'Not shared with anyone yet.';
    list.appendChild(empty);
    return;
  }

  data.shares.forEach((share) => {
    const item = document.createElement('li');
    item.className = 'share-item';
    item.innerHTML = `
      <span class="avatar">${escapeHtml(share.user.name[0])}</span>
      <span class="share-item-meta">
        <span class="share-item-name">${escapeHtml(share.user.name)}</span>
        <span class="share-item-email">${escapeHtml(share.user.email)}</span>
      </span>
      <span class="badge">Can edit</span>
      <button class="btn-icon share-remove" data-share-id="${share.id}"
              title="Remove access" aria-label="Remove ${escapeHtml(share.user.name)}">✕</button>`;
    list.appendChild(item);
  });

  list.querySelectorAll('.share-remove').forEach((button) => {
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await api(`/api/documents/${window.DOC.id}/shares/${button.dataset.shareId}`, {
          method: 'DELETE',
        });
        toast('Access removed.', 'success');
        await loadShares();
      } catch (error) {
        toast(error.message, 'error');
        button.disabled = false;
      }
    });
  });
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (c) =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

async function loadShares() {
  try {
    const data = await api(`/api/documents/${window.DOC.id}/shares`);
    renderShares(data);
  } catch (error) {
    list.innerHTML = `<li class="share-empty muted">${escapeHtml(error.message)}</li>`;
  }
}

function openModal() {
  modal.hidden = false;
  errorBox.hidden = true;
  emailInput.value = '';
  loadShares();
  setTimeout(() => emailInput.focus(), 50);
}

function closeModal() {
  modal.hidden = true;
}

openBtn.addEventListener('click', openModal);
modal.querySelectorAll('[data-close-modal]').forEach((el) => el.addEventListener('click', closeModal));
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && !modal.hidden) closeModal();
});

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  errorBox.hidden = true;

  const email = emailInput.value.trim();
  if (!email) {
    showError('Enter an email address.');
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = 'Sharing…';

  try {
    const result = await api(`/api/documents/${window.DOC.id}/shares`, {
      method: 'POST',
      body: { email },
    });
    emailInput.value = '';
    toast(`Shared with ${result.share.user.name}.`, 'success');
    await loadShares();
  } catch (error) {
    showError(error.message);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = 'Share';
  }
});
