/* Compare page: 3D tilt, best-price + "differences only", column hover, sticky mini header, mobile card dots,
   animated removal. Add / remove forms still work without JS (they post and redirect back).
   Counters in the header / bottom bar are updated here ([data-compare-count], like wishlist.js). */
(function () {
  'use strict';
  var page = document.querySelector('[data-cmp]');
  if (!page) return;

  var board = page.querySelector('[data-cmp-board]');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var fine = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  var max = parseInt(page.getAttribute('data-max'), 10) || 4;
  var shop = page.getAttribute('data-shop') || '/';
  var diffBox = page.querySelector('[data-cmp-diff]');

  function $all(sel, root) { return [].slice.call((root || page).querySelectorAll(sel)); }

  /* ---------- hero slots: one per product, empty ones link to the shop ---------- */
  var stage = page.querySelector('[data-cmp-stage]');
  function buildSlots() {
    if (!stage) return;
    var have = stage.querySelectorAll('.cmp-slot').length;
    for (var i = have; i < max; i++) {
      var a = document.createElement('a');
      a.className = 'cmp-slot is-empty';
      a.style.setProperty('--k', i);
      a.href = shop; a.tabIndex = -1;
      a.innerHTML = '<i class="bi bi-plus-lg"></i>';
      stage.appendChild(a);
    }
  }

  /* ---------- toast (same element as wishlist.js) ---------- */
  function toast(message, isError) {
    if (!message) return;
    var box = document.getElementById('bk-toast');
    if (!box) {
      box = document.createElement('div');
      box.id = 'bk-toast'; box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite');
      document.body.appendChild(box);
    }
    box.textContent = message;
    box.classList.toggle('error', !!isError);
    box.classList.add('show');
    clearTimeout(box._t);
    box._t = setTimeout(function () { box.classList.remove('show'); }, 2600);
  }

  /* ---------- differences, best price, counters ---------- */
  function norm(s) { return (s || '').replace(/\s+/g, ' ').trim(); }

  function refresh() {
    if (!board) return;
    var cards = $all('.cmp-pcard', board);
    var n = cards.length, diffs = 0;
    board.style.setProperty('--n', n);

    $all('[data-cmp-row]', board).forEach(function (row) {
      var vals = $all('.cmp-cell', row).map(function (c) { var v = c.querySelector('.cmp-val'); return norm(v && v.textContent); });
      var same = vals.length < 2 || vals.every(function (v) { return v === vals[0]; });
      row.classList.toggle('is-same', same);
      row.classList.toggle('is-diff', !same);
      if (!same) diffs++;
    });

    /* lowest price gets the gold frame (only when prices really differ) */
    var prices = cards.map(function (c) { return parseFloat(c.getAttribute('data-price')); });
    var lo = Math.min.apply(null, prices), hi = Math.max.apply(null, prices);
    var showBest = n > 1 && isFinite(lo) && hi > lo;
    cards.forEach(function (card, i) {
      var best = showBest && prices[i] === lo;
      card.classList.toggle('is-best', best);
      var badge = card.querySelector('[data-cmp-best]');
      if (badge) badge.hidden = !best;
      var cell = board.querySelector('[data-cmp-row="price"] .cmp-cell[data-pid="' + card.getAttribute('data-pid') + '"]');
      if (cell) cell.classList.toggle('is-best', best);
    });

    var count = page.querySelector('[data-cmp-diffcount]');
    if (count) { count.textContent = diffs; count.hidden = !diffs; }
    var toggle = diffBox && diffBox.closest('.cmp-diffbtn');
    if (toggle) toggle.hidden = n < 2;
    var allSame = page.querySelector('[data-cmp-allsame]');
    if (allSame) allSame.hidden = !(n > 1 && diffs === 0 && board.getAttribute('data-diff') === '1');

    $all('[data-cmp-count]').forEach(function (el) { el.textContent = n; });
    $all('.cmp-slot', stage || page).forEach(function (slot) {
      var pid = slot.getAttribute('data-pid');
      if (pid && !board.querySelector('.cmp-pcard[data-pid="' + pid + '"]')) {
        slot.classList.add('is-empty'); slot.removeAttribute('data-pid'); slot.href = shop;
      }
    });
    buildDots();
  }

  function setDiff(on) {
    board.setAttribute('data-diff', on ? '1' : '0');
    refresh();
    try { localStorage.setItem('cmp-diff', on ? '1' : '0'); } catch (e) {}
  }
  if (board && diffBox) {
    var saved = null;
    try { saved = localStorage.getItem('cmp-diff'); } catch (e) {}
    diffBox.checked = saved === '1';
    diffBox.addEventListener('change', function () { setDiff(diffBox.checked); });
  }

  /* ---------- column hover (desktop): highlight the same product in every row ---------- */
  if (board && fine) {
    board.addEventListener('pointerover', function (e) {
      var el = e.target.closest && e.target.closest('.cmp-cell[data-pid]');
      var pid = el ? el.getAttribute('data-pid') : null;
      $all('.is-hot', board).forEach(function (x) { x.classList.remove('is-hot'); });
      if (pid) $all('[data-pid="' + pid + '"]', board).forEach(function (x) {
        if (x.classList.contains('cmp-cell') || x.classList.contains('cmp-mini-item')) x.classList.add('is-hot');
      });
    });
    board.addEventListener('pointerleave', function () { $all('.is-hot', board).forEach(function (x) { x.classList.remove('is-hot'); }); });
  }

  /* ---------- 3D tilt of cards + hero stage ---------- */
  if (fine && !reduce) {
    page.addEventListener('pointermove', function (e) {
      var card = e.target.closest && e.target.closest('[data-cmp-tilt]');
      if (!card) return;
      var inner = card.firstElementChild, glare = card.querySelector('.cmp-glare');
      var r = card.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      inner.style.setProperty('--ry', ((x - 0.5) * 12).toFixed(2) + 'deg');
      inner.style.setProperty('--rx', ((0.5 - y) * 12).toFixed(2) + 'deg');
      if (glare) { glare.style.setProperty('--gx', (x * 100).toFixed(0) + '%'); glare.style.setProperty('--gy', (y * 100).toFixed(0) + '%'); }
    });
    page.addEventListener('pointerout', function (e) {
      var card = e.target.closest && e.target.closest('[data-cmp-tilt]');
      if (!card || card.contains(e.relatedTarget)) return;
      card.firstElementChild.style.setProperty('--rx', '0deg');
      card.firstElementChild.style.setProperty('--ry', '0deg');
    });
    var hero = page.querySelector('.cmp-hero');
    if (hero && stage) {
      hero.addEventListener('pointermove', function (e) {
        var r = hero.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
        stage.style.transform = 'rotateY(' + (x * 14).toFixed(2) + 'deg) rotateX(' + (-y * 10).toFixed(2) + 'deg)';
      });
      hero.addEventListener('pointerleave', function () { stage.style.transform = ''; });
    }
  }

  /* ---------- sticky mini header (desktop) ---------- */
  var mini = page.querySelector('[data-cmp-mini]');
  var strip = page.querySelector('[data-cmp-products]');
  function headerOffset() {
    var h = document.querySelector('#header, header.header, .header');
    if (!h) return 0;
    var pos = getComputedStyle(h).position;
    return (pos === 'fixed' || pos === 'sticky') ? Math.round(h.getBoundingClientRect().height) : 0;
  }
  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () {
      ticking = false;
      if (!mini || !strip) return;
      var top = headerOffset();
      mini.style.setProperty('--cmp-top', top + 'px');
      mini.classList.toggle('is-on', strip.getBoundingClientRect().bottom < top + 8);
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  /* ---------- phone: dots under the swipeable card strip ---------- */
  var dots = page.querySelector('[data-cmp-dots]');
  function buildDots() {
    if (!dots || !strip) return;
    var n = $all('.cmp-pcard', strip).length;
    if (dots.children.length !== n) {
      dots.innerHTML = '';
      for (var i = 0; i < n; i++) dots.appendChild(document.createElement('span'));
    }
    dots.hidden = n < 2;
    updateDots();
  }
  function updateDots() {
    if (!dots || !strip) return;
    var cards = $all('.cmp-pcard', strip), r = strip.getBoundingClientRect(), mid = r.left + r.width / 2, best = 0, d = Infinity;
    cards.forEach(function (c, i) {
      var b = c.getBoundingClientRect(), dist = Math.abs(b.left + b.width / 2 - mid);
      if (dist < d) { d = dist; best = i; }
    });
    [].forEach.call(dots.children, function (s, i) { s.classList.toggle('is-on', i === best); });
  }
  if (strip) {
    var dt = false;
    strip.addEventListener('scroll', function () {
      if (dt) return; dt = true;
      requestAnimationFrame(function () { dt = false; updateDots(); });
    }, { passive: true });
  }

  /* ---------- animated removal ---------- */
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (!form.classList || !form.classList.contains('cmp-remove-form') || !window.fetch || !board) return;
    event.preventDefault();
    var pid = form.getAttribute('data-pid');
    var parts = $all('[data-pid="' + pid + '"]', board).filter(function (el) { return el.classList.contains('cmp-pcard') || el.classList.contains('cmp-cell'); });
    parts.forEach(function (el) { el.classList.add('is-leaving'); });

    fetch(form.action, {
      method: 'POST', body: new FormData(form), credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' }
    }).then(function (response) {
      return response.json();
    }).then(function (data) {
      $all('[data-compare-count]').forEach(function (el) { el.textContent = data.compare_count; });
      if (!data.ok) { parts.forEach(function (el) { el.classList.remove('is-leaving'); }); toast(data.message, true); return; }
      toast(data.message);
      setTimeout(function () {
        if (!data.compare_count) { window.location.reload(); return; }   // list is empty now: show the empty state
        $all('[data-pid="' + pid + '"]', board).forEach(function (el) { el.remove(); });
        refresh();
      }, reduce ? 0 : 380);
    }).catch(function () {
      form.submit();   // anything unexpected: normal page load
    });
  });

  buildSlots();
  if (board) { setDiff(diffBox ? diffBox.checked : false); onScroll(); }
})();
