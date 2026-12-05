const logoutChannel = typeof BroadcastChannel === 'function'
  ? new BroadcastChannel('timebank-auth')
  : null;

if (document.body.hasAttribute('data-signed-out')) {
  logoutChannel?.postMessage('logout');
  logoutChannel?.close();
}

if (document.body.hasAttribute('data-private-page')) {
  function obscurePrivatePage() {
    document.documentElement.classList.add('private-page-paused');
  }

  window.addEventListener('pagehide', (event) => {
    if (event.persisted) obscurePrivatePage();
  });

  window.addEventListener('pageshow', (event) => {
    if (event.persisted) {
      obscurePrivatePage();
      window.location.reload();
    }
  });

  logoutChannel?.addEventListener('message', (event) => {
    if (event.data === 'logout') {
      obscurePrivatePage();
      window.location.reload();
    }
  });
}
