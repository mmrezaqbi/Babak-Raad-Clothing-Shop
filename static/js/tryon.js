/* Virtual try-on window of the product page (tryon/templates/tryon/button.html). */
(function () {
  'use strict';
  var modalEl = document.getElementById('tryon-modal');
  if (!modalEl) return;
  document.body.appendChild(modalEl);          // out of animated / transformed wrappers: "fixed" means the screen

  var MSG = modalEl.dataset;
  var POLL_MS = 4000, FIRST_POLL_MS = 3000, MAX_WAIT_MS = 4 * 60 * 1000, MAX_BYTES = 15 * 1024 * 1024;

  var form = document.getElementById('tryon-form');
  var photo = document.getElementById('tryon-photo');
  var preview = document.getElementById('tryon-preview');
  var dropHint = document.getElementById('tryon-drop-hint');
  var consent = document.getElementById('tryon-consent');
  var errorBox = document.getElementById('tryon-error');
  var resultImg = document.getElementById('tryon-result');
  var resultLink = document.getElementById('tryon-open-image');
  var submitBtn = form.querySelector('[type="submit"]');
  var steps = [].slice.call(modalEl.querySelectorAll('[data-step]'));
  var previewUrl = null, timer = null, busy = false;

  function show(step) {
    steps.forEach(function (el) { el.hidden = el.getAttribute('data-step') !== step; });
  }
  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }
  function backToForm(message) {
    busy = false;
    clearTimeout(timer);
    submitBtn.disabled = false;
    show('form');
    if (message) showError(message);
  }
  function json(response) {
    return response.json().catch(function () { return { ok: false }; });
  }

  // open from every "Virtual Try-On" button (bootstrap is looked up at click time: it may load after this file)
  [].forEach.call(document.querySelectorAll('[data-tryon-open]'), function (button) {
    button.addEventListener('click', function () {
      if (window.bootstrap) window.bootstrap.Modal.getOrCreateInstance(modalEl).show();
    });
  });

  // preview of the chosen photo (stays on this device; nothing is uploaded before "Try it on")
  photo.addEventListener('change', function () {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    var file = photo.files[0];
    errorBox.hidden = true;
    if (!file) { previewUrl = null; preview.hidden = true; dropHint.hidden = false; return; }
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    preview.hidden = false;
    dropHint.hidden = true;
  });

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    if (busy) return;
    errorBox.hidden = true;
    var file = photo.files[0];
    if (!file) return showError(MSG.msgChoose);
    if (file.size > MAX_BYTES) return showError(MSG.msgTooBig);
    if (!consent.checked) return showError(MSG.msgConsent);

    busy = true;
    submitBtn.disabled = true;
    show('working');
    fetch(form.action, {
      method: 'POST', body: new FormData(form), credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' }
    }).then(json).then(function (data) {
      if (!data.ok) return backToForm(data.error || MSG.msgNetwork);
      poll(data.request_id, Date.now(), FIRST_POLL_MS);
    }).catch(function () { backToForm(MSG.msgNetwork); });
  });

  function statusUrl(id) { return MSG.statusUrl.replace(/0\/$/, id + '/'); }

  // The service answers within a minute or so; we ask our own server (which asks the service) every few seconds.
  function poll(id, startedAt, delay) {
    timer = setTimeout(function () {
      if (Date.now() - startedAt > MAX_WAIT_MS) return backToForm(MSG.msgTimeout);
      fetch(statusUrl(id), { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
        .then(json).then(function (data) {
          if (data.ok === false) return backToForm(data.error || MSG.msgNetwork);
          if (data.state === 'done') return finish(data.result_url);
          if (data.state === 'error') return backToForm(data.error);
          poll(id, startedAt, POLL_MS);
        }).catch(function () { poll(id, startedAt, POLL_MS); });          // a lost connection: keep trying until the time is up
    }, delay);
  }

  function finish(url) {
    busy = false;
    submitBtn.disabled = false;
    resultImg.onerror = function () { backToForm(MSG.msgExpired); };
    resultImg.src = url;
    resultLink.href = url;
    show('done');
  }

  document.getElementById('tryon-again').addEventListener('click', function () {
    resultImg.removeAttribute('src');
    backToForm();
  });
})();
