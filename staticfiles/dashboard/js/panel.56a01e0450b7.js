(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  var isRtl = document.documentElement.dir === "rtl";
  var leaving = false;                       // set when the page is being left on purpose (no "unsaved changes" prompt)

  // stagger index for entrance animations (siblings appear one after another)
  $$(".tiles .tile, .cols > *, .content > .panel, .tbl tbody tr, .grid .fld, .chips .chip").forEach(function (el) {
    el.style.setProperty("--i", Math.min(Array.prototype.indexOf.call(el.parentNode.children, el), 14));
  });

  // the sticky bars below the top bar need its height (it wraps on phones)
  var topBar = $(".top");
  function measureTop() { if (topBar) document.documentElement.style.setProperty("--top-h", topBar.offsetHeight + "px"); }
  measureTop();
  window.addEventListener("resize", measureTop, { passive: true });

  // cursor spotlight and 3D tilt only make sense with a mouse; touch screens skip them (saves battery and jank)
  if (finePointer) {
    $$(".panel, .tile").forEach(function (el) {
      el.addEventListener("pointermove", function (e) {
        var r = el.getBoundingClientRect();
        el.style.setProperty("--mx", (e.clientX - r.left) + "px");
        el.style.setProperty("--my", (e.clientY - r.top) + "px");
      });
    });
    if (!reduce) {
      $$(".tilt, .tilt-soft").forEach(function (el) {
        var max = el.classList.contains("tilt-soft") ? 2.5 : 9, raf = 0;
        el.addEventListener("mousemove", function (e) {
          if (raf) return;
          raf = requestAnimationFrame(function () {
            raf = 0;
            var r = el.getBoundingClientRect();
            var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
            el.style.transition = "transform .12s ease-out, box-shadow .35s, translate .35s, border-color .35s";
            el.style.transform = "perspective(900px) rotateX(" + (-y * max) + "deg) rotateY(" + (x * max) + "deg)";
          });
        });
        el.addEventListener("mouseleave", function () {
          el.style.transition = "transform .7s cubic-bezier(.2,.8,.2,1), box-shadow .35s, translate .35s, border-color .35s";
          el.style.transform = "";
        });
      });
    }
  }

  // sidebar drawer (phones and tablets): backdrop, Escape, closes after choosing a page
  var side = $("#side"), menuBtn = $("#menuBtn"), scrim = $("#scrim");
  function setMenu(open) {
    if (!side) return;
    side.classList.toggle("open", open);
    document.body.classList.toggle("menu-open", open);
    if (scrim) scrim.hidden = !open;
    if (menuBtn) menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  if (menuBtn) menuBtn.addEventListener("click", function () { setMenu(!side.classList.contains("open")); });
  if (scrim) scrim.addEventListener("click", function () { setMenu(false); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  window.addEventListener("resize", function () { if (window.innerWidth > 900) setMenu(false); }, { passive: true });
  if (side) $$("a", side).forEach(function (a) { a.addEventListener("click", function () { setMenu(false); }); });

  // multi-selects become tappable chips (+ a filter box for long lists); the real <select> stays in the form
  function enhanceMulti(sel) {
    if (sel.dataset.enhanced) return;
    sel.dataset.enhanced = "1";
    var wrap = document.createElement("div");
    wrap.className = "msel";
    var q = null;
    if (sel.options.length > 10) {
      q = document.createElement("input");
      q.type = "search";
      q.className = "p-input msel-q";
      q.placeholder = document.body.dataset.tFilter || "";
      q.setAttribute("aria-label", q.placeholder);
      wrap.appendChild(q);
    }
    var list = document.createElement("div");
    list.className = "msel-list";
    list.setAttribute("role", "group");
    var chips = Array.prototype.map.call(sel.options, function (o) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "msel-chip";
      b.textContent = o.text;
      b.setAttribute("aria-pressed", o.selected ? "true" : "false");
      b.addEventListener("click", function () {
        o.selected = !o.selected;
        b.setAttribute("aria-pressed", o.selected ? "true" : "false");
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      });
      list.appendChild(b);
      return b;
    });
    wrap.appendChild(list);
    if (q) q.addEventListener("input", function () {
      var needle = q.value.trim().toLowerCase();
      chips.forEach(function (b) { b.hidden = !!needle && b.textContent.toLowerCase().indexOf(needle) === -1; });
    });
    sel.hidden = true;
    sel.insertAdjacentElement("afterend", wrap);
  }
  $$("select[multiple]").forEach(enhanceMulti);

  // images / videos / files: live preview, drag & drop highlight, "choose a new file" and "remove" never both
  function enhanceMedia(box) {
    if (box.dataset.ready) return;
    box.dataset.ready = "1";
    var input = $("input[type=file]", box), prev = $(".imgf-prev", box), meta = $(".imgf-meta", box),
        note = $(".imgf-note", box), clear = $("input[type=checkbox]", box), original = prev.innerHTML, url = null;
    function size(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }
    function restore() {
      if (url) { URL.revokeObjectURL(url); url = null; }
      prev.innerHTML = original;
      prev.classList.remove("is-new");
      meta.textContent = meta.dataset.current || "";
      note.textContent = "";
    }
    input.addEventListener("change", function () {
      var f = input.files && input.files[0];
      if (!f) { restore(); return; }
      if (clear) { clear.checked = false; box.classList.remove("will-clear"); }
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(f);
      var el;
      meta.textContent = f.name + " · " + size(f.size);
      if (f.type.indexOf("image/") === 0) {
        el = document.createElement("img");
        el.alt = "";
        el.onload = function () { meta.textContent = f.name + " · " + el.naturalWidth + "×" + el.naturalHeight + " · " + size(f.size); };
        el.src = url;
      } else if (f.type.indexOf("video/") === 0) {
        el = document.createElement("video");
        el.controls = true; el.muted = true; el.preload = "metadata"; el.setAttribute("playsinline", "");
        el.src = url;
      } else {
        el = document.createElement("span");
        el.className = "imgf-ph";
        el.innerHTML = '<i class="bi bi-file-earmark-text"></i>';
      }
      prev.innerHTML = "";
      prev.appendChild(el);
      prev.classList.add("is-new");
      note.textContent = box.dataset.tPicked || "";
    });
    if (clear) clear.addEventListener("change", function () {
      box.classList.toggle("will-clear", clear.checked);
      if (clear.checked) { input.value = ""; restore(); note.textContent = box.dataset.tRemoved || ""; }
      else note.textContent = "";
    });
    ["dragenter", "dragover"].forEach(function (n) { box.addEventListener(n, function () { box.classList.add("is-drag"); }); });
    ["dragleave", "drop"].forEach(function (n) { box.addEventListener(n, function () { box.classList.remove("is-drag"); }); });
  }
  $$("[data-media]").forEach(enhanceMedia);

  // inline formsets: every row is a card; "new row" clones the <template>
  $$(".inl").forEach(function (box) {
    var p = box.dataset.prefix, total = $("#id_" + p + "-TOTAL_FORMS", box);
    var tpl = $("template", box), body = $(".rows", box), add = $(".add-row", box), empty = $(".rows-empty", box);
    if (!total || !tpl || !body || !add) return;
    function refresh() {
      if (empty) empty.hidden = $$(".rowcard", body).some(function (r) { return r.style.display !== "none"; });
    }
    function hook(row) {
      var del = $(".rc-del input", row);
      if (!del) return;
      del.addEventListener("change", function () {
        row.classList.toggle("will-delete", del.checked);
        if (del.checked && row.classList.contains("is-new")) { row.style.display = "none"; refresh(); }   // a row that was never saved just disappears
      });
    }
    $$(".rowcard", body).forEach(hook);
    box.addRow = function (silent) {
      var n = parseInt(total.value, 10);
      body.insertAdjacentHTML("beforeend", tpl.innerHTML.replace(/__prefix__/g, n));
      total.value = n + 1;
      var row = body.lastElementChild;
      row.classList.add("is-new");
      hook(row);
      $$("[data-media]", row).forEach(enhanceMedia);
      $$("select[multiple]", row).forEach(enhanceMulti);
      refresh();
      if (!silent) { var first = $("input:not([type=hidden]):not([type=checkbox]), select, textarea", row); if (first) first.focus(); }
      return row;
    };
    add.addEventListener("click", function () { box.addRow(false); });
    refresh();
  });

  // product form: ticking sizes / colours fills the stock-combination rows at once (no save or reload needed)
  (function () {
    var sizesSel = document.getElementById("id_sizes"), colorsSel = document.getElementById("id_colors");
    if (!sizesSel || !colorsSel) return;
    var box = null;
    $$(".inl").forEach(function (b) {
      var t = $("template", b);
      if (t && /-size"/.test(t.innerHTML) && /-color"/.test(t.innerHTML) && /-stock"/.test(t.innerHTML)) box = b;
    });
    if (!box || !box.addRow) return;
    var body = $(".rows", box);
    var hint = document.createElement("p");
    hint.className = "muted";
    hint.textContent = document.body.dataset.comboHint || "";
    $("h2", box).insertAdjacentElement("afterend", hint);

    function selected(sel) { return Array.prototype.map.call(sel.selectedOptions, function (o) { return o.value; }); }
    function parts(tr) {
      return {
        size: $('select[name$="-size"]', tr), color: $('select[name$="-color"]', tr),
        stock: $('input[name$="-stock"]', tr), del: $('input[name$="-DELETE"]', tr),
        id: $('input[name$="-id"]', tr)
      };
    }
    function rows() {
      return $$(".rowcard", body).filter(function (tr) { var r = parts(tr); return r.size && r.color; });
    }
    function drop(tr, isNew) {
      var d = parts(tr).del;
      tr.classList.add("will-delete");
      if (d) d.checked = true;
      if (isNew) { if (d) tr.style.display = "none"; else tr.remove(); }
    }
    function restore(tr) {
      var d = parts(tr).del;
      tr.classList.remove("will-delete");
      tr.style.display = "";
      if (d) d.checked = false;
    }

    function sync() {
      var sizes = selected(sizesSel), colors = selected(colorsSel);
      if (!sizes.length && !colors.length) return;
      var wanted = {}, order = [];
      (sizes.length ? sizes : [""]).forEach(function (s) {
        (colors.length ? colors : [""]).forEach(function (c) { wanted[s + "|" + c] = [s, c]; order.push(s + "|" + c); });
      });
      var have = {};
      rows().forEach(function (tr) {
        var r = parts(tr), key = r.size.value + "|" + r.color.value, isNew = !(r.id && r.id.value);
        if (wanted[key]) {
          have[key] = true;
          if (tr.classList.contains("will-delete")) restore(tr);
        } else if (!tr.classList.contains("will-delete")) {
          if (isNew && tr.classList.contains("new-combo")) drop(tr, true);
          else if (!isNew && (parseInt(r.stock.value, 10) || 0) === 0) drop(tr, false);   // rows that hold stock are kept
        }
      });
      order.forEach(function (key) {
        if (have[key]) return;
        var tr = box.addRow(true), r = parts(tr);
        r.size.value = wanted[key][0];
        r.color.value = wanted[key][1];
        tr.classList.add("new-combo");
      });
    }
    sizesSel.addEventListener("change", sync);
    colorsSel.addEventListener("change", sync);
  })();

  // arrow keys move between the tabs of a tab list (mirrored in right-to-left pages)
  function arrowTabs(buttons, open) {
    buttons.forEach(function (b, i) {
      b.addEventListener("keydown", function (e) {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight" && e.key !== "Home" && e.key !== "End") return;
        var next;
        if (e.key === "Home") next = buttons[0];
        else if (e.key === "End") next = buttons[buttons.length - 1];
        else {
          var forward = (e.key === "ArrowRight") !== isRtl;
          next = buttons[(i + (forward ? 1 : buttons.length - 1)) % buttons.length];
        }
        e.preventDefault();
        open(next);
        next.focus();
      });
    });
  }

  // edit forms: section tabs (one per fieldset / inline table) and language tabs (one attribute decides the language)
  $$("form[data-section]").forEach(function (form) {
    var secButtons = $$(".sec-tabs [data-sec]", form), panes = $$(".tabpane", form), langBar = $(".lang-tabs", form);
    var key = "panel-tab:" + location.pathname;

    function syncLangBar() {
      if (!langBar) return;
      var active = panes.filter(function (p) { return !p.hidden; })[0];
      langBar.classList.toggle("is-idle", !(active && $("[data-lang]", active)));
    }
    function openSection(id) {
      form.dataset.section = id;
      secButtons.forEach(function (b) {
        var on = b.dataset.sec === id;
        b.setAttribute("aria-selected", on ? "true" : "false");
        b.tabIndex = on ? 0 : -1;
        if (on && b.scrollIntoView) b.scrollIntoView({ block: "nearest", inline: "center" });
      });
      panes.forEach(function (p) { p.hidden = p.dataset.pane !== id; });
      syncLangBar();
      try { sessionStorage.setItem(key, id); } catch (e) { /* private mode */ }
    }
    // phones: "previous / next section" buttons at the bottom of every tab, so nobody has to scroll back up
    function addPaneNav() {
      if (secButtons.length < 2 || secButtons.length !== panes.length) return;
      panes.forEach(function (pane, i) {
        var nav = document.createElement("div");
        nav.className = "pane-nav";
        [[i - 1, "prev"], [i + 1, "next"]].forEach(function (pair) {
          var j = pair[0], b = secButtons[j];
          if (!b) { nav.appendChild(document.createElement("span")); return; }
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "btn ghost sm";
          var back = pair[1] === "prev", icon = document.createElement("i");
          icon.className = "bi " + ((back !== isRtl) ? "bi-chevron-left" : "bi-chevron-right");
          var label = document.createElement("span");
          label.textContent = $("span", b).textContent;
          if (back) { btn.appendChild(icon); btn.appendChild(label); } else { btn.appendChild(label); btn.appendChild(icon); }
          btn.addEventListener("click", function () {
            openSection(b.dataset.sec);
            var bar = $(".formbar", form);
            window.scrollTo({ top: Math.max(0, (bar || form).getBoundingClientRect().top + window.pageYOffset - (topBar ? topBar.offsetHeight : 0) - 8) });
          });
          nav.appendChild(btn);
        });
        pane.appendChild(nav);
      });
    }
    if (secButtons.length) {
      form.dataset.tabsReady = "1";
      addPaneNav();
      secButtons.forEach(function (b) { b.addEventListener("click", function () { openSection(b.dataset.sec); }); });
      arrowTabs(secButtons, function (b) { openSection(b.dataset.sec); });
      var failed = $(".sec-tabs .has-error", form), saved = null;
      try { saved = sessionStorage.getItem(key); } catch (e) { saved = null; }
      if (!failed && saved && secButtons.some(function (b) { return b.dataset.sec === saved; })) openSection(saved);
      else openSection(form.dataset.section);
    }

    var langButtons = $$(".lang-tabs [data-go]", form);
    function openLang(button) {
      form.dataset.tab = button.dataset.go;
      langButtons.forEach(function (b) {
        b.setAttribute("aria-selected", b === button ? "true" : "false");
        b.tabIndex = b === button ? 0 : -1;
      });
    }
    langButtons.forEach(function (b) {
      b.tabIndex = b.getAttribute("aria-selected") === "true" ? 0 : -1;
      b.addEventListener("click", function () { openLang(b); });
    });
    arrowTabs(langButtons, openLang);
    syncLangBar();
  });

  // unsaved changes: a note next to "Save", a warning before leaving, Ctrl/Cmd+S to save
  (function () {
    var dirty = false;
    function mark() { if (!dirty) { dirty = true; document.body.classList.add("is-dirty"); } }
    var forms = $$(".content form[method=post], form[enctype]");
    forms.forEach(function (f) {
      f.addEventListener("input", mark);
      f.addEventListener("change", mark);
      f.addEventListener("submit", function () { leaving = true; });
    });
    window.addEventListener("beforeunload", function (e) {
      if (dirty && !leaving) { e.preventDefault(); e.returnValue = ""; }
    });
    // switching the panel language reloads the page: ask first when a form has unsaved changes
    $$(".lang-switch").forEach(function (f) {
      f.addEventListener("submit", function (e) {
        if (dirty && !window.confirm(f.dataset.confirm)) e.preventDefault();
        else leaving = true;
      });
    });
    var editForm = $("form.editform");
    if (editForm) document.addEventListener("keydown", function (e) {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && String(e.key).toLowerCase() === "s") {
        e.preventDefault();
        if (editForm.requestSubmit) editForm.requestSubmit(); else editForm.submit();
      }
    });
  })();

  // fade success toasts
  $$(".toast.success").forEach(function (t) { setTimeout(function () { t.style.display = "none"; }, 4500); });
})();
