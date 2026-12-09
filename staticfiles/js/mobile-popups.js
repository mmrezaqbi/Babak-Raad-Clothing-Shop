/* Mobile popups helper: dim backdrop behind header dropdowns (language menu...) on phones / tablets.
   Bootstrap modals already have their own backdrop; this only covers dropdowns, which have none.
   Tap on the backdrop closes the open menu. Layout itself is done in css/mobile-popups.css. */
(function () {
  'use strict';

  var query = window.matchMedia ? window.matchMedia('(max-width: 991.98px)') : null;
  var root = document.documentElement;
  var current = null;                       /* the toggle button of the open header dropdown */

  var backdrop = document.createElement('div');
  backdrop.className = 'bk-popup-backdrop';
  backdrop.setAttribute('aria-hidden', 'true');
  document.body.appendChild(backdrop);

  function isMobile() { return query ? query.matches : window.innerWidth < 992; }

  document.addEventListener('show.bs.dropdown', function (event) {
    if (!isMobile() || !event.target.closest || !event.target.closest('#header')) return;
    current = event.target;
    root.classList.add('bk-popup-open');
  });

  document.addEventListener('hidden.bs.dropdown', function (event) {
    if (event.target !== current) return;
    current = null;
    root.classList.remove('bk-popup-open');
  });

  backdrop.addEventListener('click', function () {
    if (!current || !window.bootstrap || !bootstrap.Dropdown) return;
    var instance = bootstrap.Dropdown.getInstance(current);
    if (instance) instance.hide();
  });

  /* rotated to a wide screen while a menu is open: drop the dim layer */
  if (query && query.addEventListener) {
    query.addEventListener('change', function () {
      if (!query.matches) root.classList.remove('bk-popup-open');
    });
  }
})();
