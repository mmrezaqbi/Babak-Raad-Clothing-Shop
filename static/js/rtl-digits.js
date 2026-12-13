/* rtl-digits.js — shows numbers with Persian (fa) or Arabic-Indic (ar) digits.
   Loaded by base.html only when the page language is RTL.
   - converts every text node, also content that arrives later (AJAX shop results, cart badges, price slider ...)
   - never touches <script>/<style>/<input>/<textarea>, attributes, URLs or form values, so submits keep working
   - leaves codes such as "SKU-123" or "3D" alone (digits glued to Latin letters)
   Opt out for one element with  data-latin-digits  */
(function () {
  'use strict';
  var lang = (document.documentElement.lang || '').slice(0, 2).toLowerCase();
  var SETS = {
    fa: { d: '\u06F0\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9', thousands: '\u066C', decimal: '\u066B' },
    ar: { d: '\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669', thousands: '\u066C', decimal: '\u066B' }
  };
  var set = SETS[lang];
  if (!set) return;

  var SKIP = /^(SCRIPT|STYLE|TEXTAREA|INPUT|CODE|PRE|NOSCRIPT|TEMPLATE)$/;
  var HAS_DIGIT = /[0-9]/;
  var TOKEN = /[0-9](?:[0-9,.]*[0-9])?/g;
  var NUMBER = /^(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+)$/;      // 1,250,000  1,250.50  3.5

  function digits(s) {
    return s.replace(/[0-9]/g, function (c) { return set.d.charAt(+c); });
  }

  function convert(text) {
    return text.replace(TOKEN, function (tok, off, str) {
      var before = str.slice(Math.max(0, off - 2), off);
      var after = str.charAt(off + tok.length) + str.charAt(off + tok.length + 1);
      if (/[A-Za-z_][-_.#\/]?$/.test(before) || /^[-_.#\/]?[A-Za-z_]/.test(after)) return tok;   // SKU-123, 3D, v2
      if (NUMBER.test(tok)) {
        return digits(tok).replace(/,/g, set.thousands).replace(/\./g, set.decimal);
      }
      return digits(tok);
    });
  }

  function skipped(node) {
    for (var el = node.parentNode; el && el.nodeType === 1; el = el.parentNode) {
      if (SKIP.test(el.nodeName) || el.hasAttribute('data-latin-digits') || el.isContentEditable) return true;
    }
    return false;
  }

  function fix(node) {
    var v = node.nodeValue;
    if (!v || !HAS_DIGIT.test(v) || skipped(node)) return;
    var out = convert(v);
    if (out !== v) node.nodeValue = out;            // only write when something changed (no observer loop)
  }

  function walk(root) {
    if (root.nodeType === 3) { fix(root); return; }
    if (root.nodeType !== 1 || SKIP.test(root.nodeName)) return;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var n, list = [];
    while ((n = w.nextNode())) list.push(n);
    list.forEach(fix);
  }

  function start() {
    walk(document.body);
    new MutationObserver(function (muts) {
      muts.forEach(function (m) {
        if (m.type === 'characterData') { fix(m.target); return; }
        [].forEach.call(m.addedNodes, walk);
      });
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  }

  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
