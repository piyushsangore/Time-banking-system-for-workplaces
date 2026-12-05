if (window.bootstrap?.Toast) {
  for (const notice of document.querySelectorAll('.flash-toast')) {
    const transient = notice.dataset.category === 'success' || notice.dataset.category === 'info';
    const close = notice.querySelector('.toast-close');
    close.hidden = false;
    bootstrap.Toast.getOrCreateInstance(notice, {autohide: transient, delay: 6000}).show();
    notice.addEventListener('hide.bs.toast', () => {
      if (notice.contains(document.activeElement)) document.getElementById('main-content').focus();
    });
    notice.addEventListener('hidden.bs.toast', () => notice.remove());
  }
}
