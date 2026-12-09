/* Mobile bottom bar helpers.
   - keeps the counters in sync: wishlist.js updates every [data-wishlist-count] / [data-compare-count]
     on the page, so the bar's badges follow automatically; here we only hide a badge at 0 and animate changes
   - hides the bar while a form field is focused (on-screen keyboard) */
(function () {
  'use strict';

  var bar = document.getElementById('bk-mobile-bar');
  if (!bar) return;

  /* Persian / Arabic digits -> number */
  function toNumber(text) {
    var map = { '۰': 0, '۱': 1, '۲': 2, '۳': 3, '۴': 4, '۵': 5, '۶': 6, '۷': 7, '۸': 8, '۹': 9,
                '٠': 0, '١': 1, '٢': 2, '٣': 3, '٤': 4, '٥': 5, '٦': 6, '٧': 7, '٨': 8, '٩': 9 };
    var digits = String(text || '').replace(/[۰-۹٠-٩]/g, function (c) { return map[c]; })
                                   .replace(/[^\d]/g, '');
    return parseInt(digits, 10) || 0;
  }

  function sync(badge, animate) {
    var value = toNumber(badge.textContent);
    badge.classList.toggle('is-zero', value === 0);
    if (animate && value > 0) {
      badge.classList.remove('bump');
      void badge.offsetWidth;            /* restart the animation */
      badge.classList.add('bump');
    }
  }

  [].forEach.call(bar.querySelectorAll('.bk-badge'), function (badge) {
    sync(badge, false);
    if (!window.MutationObserver) return;
    new MutationObserver(function () { sync(badge, true); })
      .observe(badge, { childList: true, characterData: true, subtree: true });
  });

  /* shop page: the centre "Filters" button opens the drawer that shop.js already manages
     (it simply clicks the original, now hidden, filters button, so all the drawer logic stays in one place) */
  var filtersBtn = bar.querySelector('[data-bk-filters]');
  if (filtersBtn) {
    var root = document.documentElement;
    filtersBtn.addEventListener('click', function (event) {
      var original = document.querySelector('.shop-filters-toggle[data-shop-open]');
      if (!original || !root.classList.contains('shop-js')) return;   /* no JS drawer: the link jumps to the filters */
      event.preventDefault();
      original.click();
    });
    if (window.MutationObserver) {
      new MutationObserver(function () {
        filtersBtn.setAttribute('aria-expanded', root.classList.contains('shop-drawer-open') ? 'true' : 'false');
      }).observe(root, { attributes: true, attributeFilter: ['class'] });
    }
  }

  /* on-screen keyboard: fixed bottom bars jump above it, so hide the bar while typing */
  var fieldSelector = 'input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=button]):not([type=submit]):not([type=file]), textarea, select';
  var timer;

  document.addEventListener('focusin', function (event) {
    if (event.target.matches && event.target.matches(fieldSelector)) {
      clearTimeout(timer);
      document.body.classList.add('bk-kb-open');
    }
  });

  document.addEventListener('focusout', function () {
    clearTimeout(timer);
    timer = setTimeout(function () { document.body.classList.remove('bk-kb-open'); }, 150);
  });
})();