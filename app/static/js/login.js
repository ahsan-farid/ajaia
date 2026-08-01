const form = document.getElementById('login-form');
const emailInput = document.getElementById('email');
const passwordInput = document.getElementById('password');
const errorBox = document.getElementById('login-error');
const submit = document.getElementById('login-submit');

// Clicking a demo account fills both fields so reviewers don't have to type.
document.querySelectorAll('.seed-user').forEach((button) => {
  button.addEventListener('click', () => {
    emailInput.value = button.dataset.email;
    passwordInput.value = window.SEED_PASSWORD || '';
    errorBox.hidden = true;
    passwordInput.focus();
  });
});

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  errorBox.hidden = true;

  const email = emailInput.value.trim();
  const password = passwordInput.value;

  if (!email || !password) {
    showError('Enter both an email address and a password.');
    return;
  }

  submit.disabled = true;
  submit.textContent = 'Signing in…';

  try {
    await api('/api/login', { method: 'POST', body: { email, password } });
    // Respect ?next= so a shared-document link survives the login redirect.
    const next = new URLSearchParams(window.location.search).get('next');
    window.location.href = next && next.startsWith('/') ? next : '/';
  } catch (error) {
    showError(error.message);
    submit.disabled = false;
    submit.textContent = 'Sign in';
    passwordInput.select();
  }
});
