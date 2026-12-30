// Keep API traffic and financial records out of Cache Storage.
self.addEventListener("fetch", (event) => {
  if (
    event.request.mode !== "navigate" ||
    new URL(event.request.url).origin !== self.location.origin
  )
    return;
  event.respondWith(
    fetch(event.request).catch(
      () =>
        new Response(
          "<!doctype html><title>Offline</title><meta name=viewport content='width=device-width'><h1>You're offline</h1><p>Reconnect to load current balances and record expenses.</p><a href='/'>Retry</a>",
          { headers: { "Content-Type": "text/html; charset=utf-8" } },
        ),
    ),
  );
});
