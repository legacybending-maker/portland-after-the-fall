// Shows alerts from the play page. They arrive with no text, so nothing about the story is in them.
self.addEventListener("push", e => e.waitUntil(self.registration.showNotification("Portland After the Fall", {
  body: "There’s news in the story. Tap to read it.", icon: "art/icon-192.png", tag: "news", renotify: true,
})));

self.addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: "window" });
    const page = open.find(c => c.url.endsWith("#play")) || open[0];
    if (!page) return self.clients.openWindow("./#play");
    await page.focus();
    return page.url.endsWith("#play") ? undefined : page.navigate("./#play");
  })());
});
