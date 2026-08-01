/* Shared helpers: API calls and toasts.
 *
 * api() centralises error handling so every caller gets a thrown Error carrying the
 * server's human-readable message. That's what keeps the UI's error copy consistent
 * with the API's error envelope.
 */

async function api(url, options = {}) {
  // cache: 'no-store' is load-bearing, not defensive boilerplate. Without it the
  // browser can serve a GET from its memory cache, so re-reading a collection
  // immediately after mutating it (share -> reload the collaborator list) returns
  // the pre-mutation response and the UI silently shows stale data.
  const opts = { credentials: 'same-origin', cache: 'no-store', ...options };

  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers = { 'Content-Type': 'application/json', Accept: 'application/json', ...opts.headers };
    if (typeof opts.body !== 'string') opts.body = JSON.stringify(opts.body);
  } else {
    opts.headers = { Accept: 'application/json', ...opts.headers };
  }

  let response;
  try {
    response = await fetch(url, opts);
  } catch (networkError) {
    throw new Error('Network error. Check your connection and try again.');
  }

  if (response.status === 401) {
    window.location.href = '/login';
    throw new Error('Your session expired. Please sign in again.');
  }

  let data = null;
  const text = await response.text();
  if (text) {
    try { data = JSON.parse(text); } catch { data = null; }
  }

  if (!response.ok) {
    const message = data?.error?.message || `Request failed (${response.status}).`;
    const error = new Error(message);
    error.status = response.status;
    error.code = data?.error?.code;
    throw error;
  }

  return data;
}

let toastTimer = null;
function toast(message, kind = 'info') {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = message;
  el.dataset.kind = kind;
  el.classList.add('is-visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('is-visible'), 3800);
}

function debounce(fn, wait) {
  let timer = null;
  const wrapped = (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
  wrapped.cancel = () => clearTimeout(timer);
  wrapped.flush = (...args) => { clearTimeout(timer); fn(...args); };
  return wrapped;
}

window.api = api;
window.toast = toast;
window.debounce = debounce;
