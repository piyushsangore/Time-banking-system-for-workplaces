const form = document.getElementById('postTaskForm');
const deadlineInput = document.getElementById('deadline');
const deadlineOffset = document.getElementById('deadlineOffset');
document.getElementById('deadlineTimezone').textContent = Intl.DateTimeFormat().resolvedOptions().timeZone;

const creditsInput = document.getElementById('credits');
const creditsError = document.getElementById('creditsError');
const currentCredits = Number(form.dataset.availableCredits) || 0;

function validateCredits() {
  const invalid = Number(creditsInput.value) > currentCredits;
  creditsError.hidden = !invalid;
  if (invalid) creditsInput.setAttribute('aria-invalid', 'true');
  else creditsInput.removeAttribute('aria-invalid');
  return !invalid;
}

creditsInput.addEventListener('input', validateCredits);
deadlineInput.addEventListener('input', () => deadlineInput.setCustomValidity(''));
form.addEventListener('submit', (event) => {
  if (!validateCredits()) {
    event.preventDefault();
    creditsInput.focus();
    return;
  }

  const selected = new Date(deadlineInput.value);
  const offset = selected.getTimezoneOffset();
  // A clock change can normalize a local time that never occurs.
  if (!Number.isFinite(offset) ||
      new Date(selected.getTime() - offset * 60_000).toISOString().slice(0, 16) !== deadlineInput.value) {
    deadlineInput.setCustomValidity('Choose a valid time in your browser timezone.');
    deadlineInput.reportValidity();
    event.preventDefault();
    return;
  }
  deadlineOffset.value = offset;
});
