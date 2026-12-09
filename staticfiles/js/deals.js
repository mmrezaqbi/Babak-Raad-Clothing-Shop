/* Deals page: tilt cards toward the pointer, parallax for the hero stage, auto-submit of the sort box.
   The countdown is handled by main.js (.countdown[data-count]); wishlist/compare buttons by wishlist.js. */
(function () {
  "use strict";
  var page = document.querySelector(".deals-3d");
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var fine = window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;

  document.querySelectorAll("[data-deals-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { if (el.form) el.form.submit(); });
  });

  if (!page || reduce || !fine) return;

  document.querySelectorAll("[data-deals-tilt]").forEach(function (card) {
    var inner = card.firstElementChild;
    var glare = card.querySelector(".deal-glare");
    card.addEventListener("pointermove", function (e) {
      var r = card.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
      inner.style.setProperty("--ry", ((x - 0.5) * 12).toFixed(2) + "deg");
      inner.style.setProperty("--rx", ((0.5 - y) * 12).toFixed(2) + "deg");
      if (glare) { glare.style.setProperty("--gx", (x * 100).toFixed(0) + "%"); glare.style.setProperty("--gy", (y * 100).toFixed(0) + "%"); }
    });
    card.addEventListener("pointerleave", function () {
      inner.style.setProperty("--rx", "0deg"); inner.style.setProperty("--ry", "0deg");
    });
  });

  var stage = document.querySelector("[data-deals-stage]");
  if (stage) {
    stage.addEventListener("pointermove", function (e) {
      var r = stage.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      stage.style.transform = "rotateY(" + (x * 14).toFixed(2) + "deg) rotateX(" + (-y * 10).toFixed(2) + "deg)";
    });
    stage.addEventListener("pointerleave", function () { stage.style.transform = ""; });
  }
})();
