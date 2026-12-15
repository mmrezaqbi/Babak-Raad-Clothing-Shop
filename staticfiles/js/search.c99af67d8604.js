/* Live (AJAX) search in the header and on the results page.
   Without JavaScript the forms still work: they submit to the results page with a normal GET. */
(function () {
  'use strict';

  var MIN_CHARS = 2, DELAY = 250, CACHE_MAX = 30;

  // <select data-auto-submit> (sort box of the results page)
  document.addEventListener('change', function (e) {
    var t = e.target;
    if (t && t.hasAttribute && t.hasAttribute('data-auto-submit') && t.form) t.form.submit();
  });

  if (!window.fetch) return;
  [].forEach.call(document.querySelectorAll('[data-search-form]'), init);

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;   // textContent only: server text is never parsed as HTML
    return node;
  }

  function init(form) {
    var input = form.querySelector('input[name="q"]');
    var panel = form.querySelector('.search-suggest');
    if (!input || !panel) return;

    var url = form.getAttribute('data-suggest-url');
    var msg = function (key) { return form.getAttribute('data-msg-' + key) || ''; };
    var timer = null, controller = null, cache = {}, cacheKeys = [], options = [], active = -1, seq = 0;

    function open() { panel.hidden = false; input.setAttribute('aria-expanded', 'true'); }
    function close() {
      panel.hidden = true; active = -1;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
    }

    function status(text) {
      panel.textContent = ''; options = []; active = -1;
      panel.appendChild(el('div', 'search-suggest__status', text));
      open();
    }

    function setActive(index) {
      if (options[active]) options[active].classList.remove('is-active');
      active = index;
      if (options[active]) {
        options[active].classList.add('is-active');
        input.setAttribute('aria-activedescendant', options[active].id);
        options[active].scrollIntoView({ block: 'nearest' });
      } else {
        input.removeAttribute('aria-activedescendant');
      }
    }

    function addOption(node) {
      node.id = (input.id || 'search') + '-opt-' + options.length;
      node.setAttribute('role', 'option');
      options.push(node);
      panel.appendChild(node);
    }

    function itemNode(item) {
      var a = el('a', 'search-suggest__item');
      a.href = item.url;
      var thumb = el('span', 'search-suggest__thumb');
      if (item.image) {
        var img = el('img');
        img.src = item.image; img.alt = ''; img.loading = 'lazy';
        thumb.appendChild(img);
      } else {
        thumb.appendChild(el('i', 'bi ' + (item.type === 'article' ? 'bi-journal-text' : 'bi-image')));
      }
      var body = el('span', 'search-suggest__body');
      body.appendChild(el('span', 'search-suggest__title', item.title));
      var meta = el('span', 'search-suggest__meta');
      if (item.meta) meta.appendChild(el('span', '', item.meta));
      if (item.price) meta.appendChild(el('strong', 'search-suggest__price', item.price));
      if (item.old_price) meta.appendChild(el('s', 'search-suggest__old', item.old_price));
      if (meta.childNodes.length) body.appendChild(meta);
      a.appendChild(thumb); a.appendChild(body);
      return a;
    }

    function group(title, list) {
      if (!list || !list.length) return;
      panel.appendChild(el('div', 'search-suggest__group', title));
      list.forEach(function (item) { addOption(itemNode(item)); });
    }

    function render(data) {
      panel.textContent = ''; options = []; active = -1;
      if (!data.products.length && !data.articles.length) { status(msg('empty')); return; }
      group(msg('products'), data.products);
      group(msg('articles'), data.articles);
      if (data.all_url) {
        var all = el('a', 'search-suggest__all', msg('all'));
        all.href = data.all_url;
        addOption(all);
      }
      open();
    }

    function load(q) {
      if (cache[q]) { render(cache[q]); return; }
      if (controller) controller.abort();
      controller = window.AbortController ? new AbortController() : null;
      var mine = ++seq;
      status(msg('loading'));
      fetch(url + '?q=' + encodeURIComponent(q), {
        credentials: 'same-origin',
        headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
        signal: controller ? controller.signal : undefined
      }).then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      }).then(function (data) {
        cache[q] = data; cacheKeys.push(q);
        if (cacheKeys.length > CACHE_MAX) delete cache[cacheKeys.shift()];
        if (mine !== seq || input.value.trim() !== q) return;   // a newer search is already running
        render(data);
      }).catch(function (err) {
        if (err && err.name === 'AbortError') return;
        if (mine === seq) status(msg('error'));
      });
    }

    input.addEventListener('input', function () {
      var q = input.value.trim();
      clearTimeout(timer);
      if (q.length < MIN_CHARS) {
        seq++; if (controller) controller.abort();
        close(); return;
      }
      timer = setTimeout(function () { load(q); }, DELAY);
    });

    input.addEventListener('focus', function () {
      if (options.length && input.value.trim().length >= MIN_CHARS) open();
    });

    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { close(); return; }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!options.length) return;
        e.preventDefault();
        if (panel.hidden) open();
        var step = e.key === 'ArrowDown' ? 1 : -1;
        setActive((active + step + options.length) % options.length);
      } else if (e.key === 'Enter' && options[active]) {
        e.preventDefault();
        window.location.href = options[active].href;
      }
    });

    form.addEventListener('submit', function () { clearTimeout(timer); seq++; if (controller) controller.abort(); });

    document.addEventListener('click', function (e) { if (!form.contains(e.target)) close(); });
  }
})();
