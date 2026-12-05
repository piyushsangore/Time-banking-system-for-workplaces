const descriptionModal = document.getElementById('task-description');
const descriptionTitle = document.getElementById('task-description-title');
const descriptionBody = document.getElementById('task-description-body');
const descriptionStatus = document.getElementById('task-description-status');
let descriptionRequest;

descriptionModal.addEventListener('show.bs.modal', async (event) => {
  const trigger = event.relatedTarget;
  descriptionRequest?.abort();
  const controller = new AbortController();
  descriptionRequest = controller;
  descriptionTitle.textContent = trigger.dataset.taskTitle;
  descriptionBody.textContent = '';
  descriptionStatus.textContent = 'Loading description…';

  try {
    const response = await fetch(trigger.dataset.descriptionUrl, {
      headers: {Accept: 'application/json'},
      signal: controller.signal,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    if (!controller.signal.aborted) {
      descriptionStatus.textContent = '';
      descriptionBody.textContent = result.description || 'No description is available.';
    }
  } catch (error) {
    if (!controller.signal.aborted) {
      descriptionStatus.textContent = error instanceof SyntaxError || error instanceof TypeError
        ? 'Could not load the description. Close it and try again.'
        : error.message;
    }
  }
});

descriptionModal.addEventListener('hide.bs.modal', () => descriptionRequest?.abort());
