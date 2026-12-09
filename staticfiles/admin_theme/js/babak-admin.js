"use strict";
(function () {
  // ---- light / dark switch (re-uses Django's own "theme" localStorage key, so
  //      Django's early theme.js applies the saved choice before first paint) ----
  function effectiveTheme() {
    var t = document.documentElement.dataset.theme;
    if (t === "light" || t === "dark") return t;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  function setTheme(mode) {
    document.documentElement.dataset.theme = mode;
    try { localStorage.setItem("theme", mode); } catch (e) {}
  }
  document.querySelectorAll(".bk-theme-toggle").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = effectiveTheme() === "dark" ? "light" : "dark";
      // small "flip" so the change feels physical
      document.documentElement.classList.add("bk-switching");
      setTheme(next);
      setTimeout(function () { document.documentElement.classList.remove("bk-switching"); }, 350);
    });
  });

  // ---- 3D tilt on dashboard cards (skipped for reduced-motion and touch) ----
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fine = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
  if (reduce || !fine) return;

  document.querySelectorAll(".bk-tilt").forEach(function (el) {
    var depth = parseFloat(el.dataset.depth || "10");
    el.addEventListener("pointermove", function (e) {
      var r = el.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5;
      var y = (e.clientY - r.top) / r.height - 0.5;
      el.classList.add("is-tilting");
      el.style.transform =
        "perspective(900px) rotateX(" + (-y * depth).toFixed(2) + "deg) rotateY(" + (x * depth * 1.4).toFixed(2) + "deg) translateZ(6px)";
    });
    el.addEventListener("pointerleave", function () {
      el.classList.remove("is-tilting");
      el.style.transform = "";
    });
  });
})();
