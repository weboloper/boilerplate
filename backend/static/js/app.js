// Oturum bittiyse HTMX giriş sayfasını listenin içine koymasın, sayfa girişe gitsin
document.addEventListener("htmx:beforeSwap", (event) => {
  const url = new URL(event.detail.xhr.responseURL, location.href);
  if (url.pathname === document.body.dataset.loginUrl) {
    event.detail.shouldSwap = false;
    location.reload();
  }
});
