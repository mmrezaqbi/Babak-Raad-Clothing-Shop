/* Wishlist & compare buttons: submit the toggle forms in the background (they work without JS too). */
(function () {
  'use strict';

  function toast(message, isError) {
    if (!message) return;
    var box = document.getElementById('bk-toast');
    if (!box) {
      box = document.createElement('div');
      box.id = 'bk-toast';
      box.setAttribute('role', 'status');
      box.setAttribute('aria-live', 'polite');
      document.body.appendChild(box);
    }
    box.textContent = message;
    box.classList.toggle('error', !!isError);
    box.classList.add('show');
    clearTimeout(box._t);
    box._t = setTimeout(function () { box.classList.remove('show'); }, 2600);
  }

  function setCount(selector, value) {
    [].forEach.call(document.querySelectorAll(selector), function (el) { el.textContent = value; });
  }

  function setActive(form, active) {
    var btn = form.querySelector('button');
    if (!btn) return;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    var icon = btn.querySelector('i.bi-heart, i.bi-heart-fill');
    if (icon) {
      icon.classList.toggle('bi-heart-fill', active);
      icon.classList.toggle('bi-heart', !active);
    }
  }

  function afterRemove(form) {
    var card = form.closest('.col-lg-3');
    if (card) {
      var grid = card.parentNode;
      card.remove();
      if (!grid.querySelector('.col-lg-3')) {
        grid.hidden = true;
        var empty = document.getElementById('wishlist-empty');
        if (empty) empty.hidden = false;
      }
    }
  }

  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.classList || !form.classList.contains('js-toggle-form') || !window.fetch) return;
    event.preventDefault();

    fetch(form.action, {
      method: 'POST',
      body: new FormData(form),
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' }
    }).then(function (response) {
      return response.json().then(function (data) { return { status: response.status, data: data }; });
    }).then(function (result) {
      var data = result.data;
      setCount('[data-wishlist-count]', data.wishlist_count);
      setCount('[data-compare-count]', data.compare_count);
      if (!data.ok) { toast(data.message, true); return; }
      toast(data.message);
      if (form.hasAttribute('data-remove-column')) { window.location.reload(); return; }
      if (form.hasAttribute('data-remove-card') && !data.active) { afterRemove(form); return; }
      setActive(form, data.active);
    }).catch(function () {
      form.submit();   // anything unexpected: fall back to a normal page load
    });
  });
})();
