/* Visit statistics: tells the server a person is looking at this page (see analytics/middleware.py). */
(function () {
  if (navigator.webdriver || !navigator.sendBeacon) return;      // automated browsers
  var sent = false;
  function send() {
    if (sent || document.visibilityState !== 'visible') return;  // prerendered or background tab: wait
    sent = true;
    var data = new URLSearchParams();
    data.append('path', location.pathname);
    data.append('referrer', document.referrer);
    data.append('utm_source', new URLSearchParams(location.search).get('utm_source') || '');
    navigator.sendBeacon('/analytics/hit/', data);
  }
  document.addEventListener('visibilitychange', send);
  send();
})();
