/* Shop page: filters apply with AJAX (no reload), live counts, price slider, collapsible widgets, mobile drawer.
   Without JS (or without fetch) the form is an ordinary GET form and everything still works. */
(function () {
  'use strict';
  var form = document.getElementById('shop-filters');
  var results = document.getElementById('shop-results');
  if (!form || !results) return;

  var root = document.documentElement;
  var ajax = !!(window.fetch && window.URLSearchParams && window.AbortController && window.FormData);
  var sidebar = document.getElementById('shop-sidebar');
  var action = form.getAttribute('action');
  root.classList.add('shop-js');

  /* keep the sticky sidebar / scroll target just under the sticky header, whatever its height */
  var header = document.getElementById('header');
  function stick() {
    if (!header) return;
    var h = Math.round(header.getBoundingClientRect().bottom);
    if (h > 0 && h < 400) document.body.style.setProperty('--shop-sticky', (h + 16) + 'px');
  }
  stick();
  window.addEventListener('resize', stick);
  window.addEventListener('load', stick);
  if (header && window.ResizeObserver) new ResizeObserver(stick).observe(header);

  /* ---------------------------------------------------------------- price slider */
  var box = form.querySelector('.shop-price');
  var price = null;
  if (box) {
    price = {
      minR: box.querySelector('.min-range'), maxR: box.querySelector('.max-range'),
      minI: box.querySelector('.min-input'), maxI: box.querySelector('.max-input'),
      outMin: box.querySelector('.out-min'), outMax: box.querySelector('.out-max'),
      bar: box.querySelector('.slider-progress'),
      low: parseFloat(box.dataset.low), high: parseFloat(box.dataset.high)
    };
  }
  function fmt(n) { return Number(n).toLocaleString('en-US'); }
  function paintPrice() {
    if (!price) return;
    var span = price.high - price.low || 1;
    var a = (parseFloat(price.minR.value) - price.low) / span * 100;
    var b = (parseFloat(price.maxR.value) - price.low) / span * 100;
    price.bar.style.left = a + '%';
    price.bar.style.width = Math.max(b - a, 0) + '%';
    price.outMin.textContent = fmt(price.minR.value);
    price.outMax.textContent = fmt(price.maxR.value);
  }
  function clampPrice(v, fallback) {
    v = parseFloat(v);
    if (isNaN(v)) v = fallback;
    return Math.min(price.high, Math.max(price.low, v));
  }
  function setPrice(min, max) {
    if (!price) return;
    price.minR.value = price.minI.value = min;
    price.maxR.value = price.maxI.value = max;
    paintPrice();
  }
  if (price) {
    price.minR.addEventListener('input', function () {
      if (parseFloat(price.minR.value) > parseFloat(price.maxR.value)) price.minR.value = price.maxR.value;
      price.minI.value = price.minR.value; paintPrice();
    });
    price.maxR.addEventListener('input', function () {
      if (parseFloat(price.maxR.value) < parseFloat(price.minR.value)) price.maxR.value = price.minR.value;
      price.maxI.value = price.maxR.value; paintPrice();
    });
    price.minI.addEventListener('change', function () {
      setPrice(Math.min(clampPrice(price.minI.value, price.low), parseFloat(price.maxR.value)), price.maxR.value);
    });
    price.maxI.addEventListener('change', function () {
      setPrice(price.minR.value, Math.max(clampPrice(price.maxI.value, price.high), parseFloat(price.minR.value)));
    });
    paintPrice();
  }

  /* ---------------------------------------------------------------- helpers */
  function params() {                       // the form as a clean query string
    var p = new URLSearchParams();
    new FormData(form).forEach(function (v, k) { if (v !== '') p.append(k, v); });
    if (price) {
      if (parseFloat(price.minI.value) <= price.low) p.delete('price_min');
      if (parseFloat(price.maxI.value) >= price.high) p.delete('price_max');
    }
    if (p.get('sort') === 'newest') p.delete('sort');
    return p;
  }
  function syncForm(p) {                    // the form from a query string (back/forward, chips)
    [].forEach.call(form.querySelectorAll('input[type=checkbox]'), function (cb) {
      cb.checked = p.getAll(cb.name).indexOf(cb.value) > -1;
      cb.disabled = false;
    });
    if (price) {
      setPrice(p.has('price_min') ? clampPrice(p.get('price_min'), price.low) : price.low,
               p.has('price_max') ? clampPrice(p.get('price_max'), price.high) : price.high);
    }
    selCounts();
  }
  function selCounts() {                    // "2" bubble on each widget head
    [].forEach.call(form.querySelectorAll('.shop-widget'), function (w) {
      var n = w.querySelectorAll('input[type=checkbox]:checked').length;
      if (w.classList.contains('shop-price') && price &&
          (parseFloat(price.minI.value) > price.low || parseFloat(price.maxI.value) < price.high)) n = 1;
      var el = w.querySelector('.sel');
      if (!el) return;
      if (n) { el.textContent = n; el.hidden = false; } else { el.hidden = true; }
    });
  }
  selCounts();

  [].forEach.call(form.querySelectorAll('.shop-color[data-hex]'), function (el) {   // light colours get a dark tick
    var h = el.dataset.hex.replace('#', '');
    if (h.length === 3) h = h.replace(/./g, '$&$&');
    var r = parseInt(h.substr(0, 2), 16), g = parseInt(h.substr(2, 2), 16), b = parseInt(h.substr(4, 2), 16);
    if (!isNaN(r) && (r * 299 + g * 587 + b * 114) / 1000 > 190) el.classList.add('light');
  });

  /* ---------------------------------------------------------------- AJAX */
  var ctrl = null, loadTimer = null, reqId = 0;

  function latin(s) {                       // Persian / Arabic digits -> 0-9 (rtl-digits.js rewrites the page text)
    return String(s == null ? '' : s)
      .replace(/[\u06F0-\u06F9]/g, function (c) { return c.charCodeAt(0) - 0x06F0; })
      .replace(/[\u0660-\u0669]/g, function (c) { return c.charCodeAt(0) - 0x0660; });
  }
  function applyCounts(counts) {
    [].forEach.call(form.querySelectorAll('[data-facet]'), function (el) {
      var facet = counts[el.dataset.facet];
      if (!facet) return;
      var n = facet[el.dataset.value];
      if (n === undefined) return;
      var input = el.querySelector('input');
      var count = el.querySelector('.count');
      if (count && latin(count.textContent) !== String(n)) {
        count.textContent = n;
        count.classList.remove('tick'); void count.offsetWidth; count.classList.add('tick');
      }
      var empty = n === 0 && !input.checked;
      el.classList.toggle('is-empty', empty);
      input.disabled = empty;
    });
  }
  function applyMeta(data) {
    [].forEach.call(document.querySelectorAll('[data-shop-badge]'), function (b) {
      b.textContent = data.chips; b.hidden = !data.chips;
    });
    var reset = form.querySelector('[data-shop-reset]');
    if (reset) reset.hidden = !data.chips;
    var apply = form.querySelector('.shop-apply');
    if (apply) apply.textContent = apply.dataset.tpl.replace('__N__', data.total);
  }

  function load(p, opts) {
    opts = opts || {};
    var qs = p.toString();
    var url = action + (qs ? '?' + qs : '');
    if (!ajax) { window.location.href = url; return; }

    if (ctrl) ctrl.abort();
    ctrl = new AbortController();
    var id = ++reqId;
    clearTimeout(loadTimer);
    loadTimer = setTimeout(function () { results.classList.add('is-loading'); }, 120);   // no flicker on fast replies

    fetch(url, {
      headers: { 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json' },
      credentials: 'same-origin', signal: ctrl.signal
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      if (id !== reqId) return;
      var hadFocus = document.activeElement && document.activeElement.id;
      var oldCount = (results.querySelector('.shop-count-text') || {}).textContent;
      results.innerHTML = data.results;
      var count = results.querySelector('.shop-count-text');
      if (count && latin(count.textContent) !== latin(oldCount)) count.classList.add('bump');
      if (hadFocus === 'shop-sort') { var s = document.getElementById('shop-sort'); if (s) s.focus(); }
      applyCounts(data.counts);
      applyMeta(data);
      selCounts();
      clearTimeout(loadTimer);
      results.classList.remove('is-loading');
      if (opts.push !== false && url !== location.pathname + location.search) history.pushState({ shop: 1 }, '', url);
      if (opts.scroll) {
        results.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
      }
    }).catch(function (err) {
      if (err && err.name === 'AbortError') return;
      window.location.href = url;            // anything went wrong: do it the old way
    });
  }

  var debounce = null;
  function queue(delay) {
    clearTimeout(debounce);
    debounce = setTimeout(function () { load(params()); }, delay || 0);
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); load(params()); closeDrawer(); });
  form.addEventListener('change', function (e) {
    var t = e.target;
    if (t.type === 'checkbox') { selCounts(); queue(80); }
    else if (t.classList.contains('min-range') || t.classList.contains('max-range') ||
             t.classList.contains('min-input') || t.classList.contains('max-input')) { selCounts(); queue(250); }
  });
  document.addEventListener('change', function (e) {     // the sort box lives in the results block
    if (e.target.matches && e.target.matches('[data-shop-sort]')) queue(0);
  });

  document.addEventListener('click', function (e) {      // chips, "clear all", pagination
    var a = e.target.closest && e.target.closest('a[data-shop-link]');
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || !ajax) return;
    e.preventDefault();
    var u = new URL(a.href, location.href);
    var p = new URLSearchParams(u.search);
    var paging = a.hasAttribute('data-shop-page');
    if (!paging) syncForm(p);
    selCounts();
    load(p, { scroll: paging });
    if (a.hasAttribute('data-shop-reset')) closeDrawer();
  });

  window.addEventListener('popstate', function () {
    var p = new URLSearchParams(location.search);
    syncForm(p);
    load(p, { push: false });
  });

  /* ---------------------------------------------------------------- collapsible widgets */
  form.addEventListener('click', function (e) {
    var head = e.target.closest('[data-shop-toggle]');
    if (!head) return;
    var w = head.closest('.shop-widget');
    var collapsed = w.classList.toggle('is-collapsed');
    head.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
  });

  /* ---------------------------------------------------------------- mobile drawer */
  var opener = document.querySelector('[data-shop-open]');
  function openDrawer() {
    root.classList.add('shop-drawer-open');
    if (opener) opener.setAttribute('aria-expanded', 'true');
    var c = sidebar && sidebar.querySelector('.shop-close'); if (c) setTimeout(function () { c.focus(); }, 60);
  }
  function closeDrawer() {
    if (!root.classList.contains('shop-drawer-open')) return;
    root.classList.remove('shop-drawer-open');
    if (opener) { opener.setAttribute('aria-expanded', 'false'); opener.focus(); }
  }
  if (opener) opener.addEventListener('click', openDrawer);
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('[data-shop-close]')) closeDrawer();
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeDrawer(); });
  window.matchMedia('(min-width: 992px)').addEventListener && window.matchMedia('(min-width: 992px)').addEventListener('change', function (m) {
    if (m.matches) root.classList.remove('shop-drawer-open');
  });

  var footer = document.querySelector('footer, #footer, .footer');
  if (opener && footer && 'IntersectionObserver' in window) {      // the floating button steps aside at the page end
    new IntersectionObserver(function (entries) {
      opener.classList.toggle('is-away', entries[0].isIntersecting);
    }).observe(footer);
  }

  window.addEventListener('pageshow', function () {       // back/forward cache: re-read the form state
    if (price) { price.minI.disabled = price.maxI.disabled = false; }
  });
})();
