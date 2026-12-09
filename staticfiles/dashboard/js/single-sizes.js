/* "تک‌سایزها" screen: a click on a row slides its price form open (loaded by AJAX); saving never reloads the page. */
(function () {
  "use strict";
  var list = document.querySelector(".ss-list");
  if (!list) return;

  function note(box, text, kind) {
    box.textContent = "";
    var p = document.createElement("p");
    p.className = kind;
    p.textContent = text;
    box.appendChild(p);
  }

  // Sends the request and puts the returned form into the row. 400 = the same form with its errors.
  function send(item, options) {
    var head = item.querySelector(".ss-head"), box = item.querySelector(".ss-inner");
    options.headers = { "X-Requested-With": "XMLHttpRequest" };
    options.credentials = "same-origin";
    return fetch(head.dataset.url, options).then(function (res) {
      if (res.redirected) { window.location.reload(); return; }          // session expired: show the login page
      if (!res.ok && res.status !== 400) throw new Error(res.status);
      return res.json().then(function (data) {
        box.innerHTML = data.html;
        var price = item.querySelector("[data-price]");
        price.hidden = !data.price;
        price.dataset.v = data.paused ? "pending" : "approved";
        price.querySelector("[data-amount]").textContent = data.price;
        item.querySelector("[data-paused]").hidden = !data.paused;
      });
    });
  }

  function setOpen(item, open) {
    item.classList.toggle("open", open);
    item.querySelector(".ss-head").setAttribute("aria-expanded", open ? "true" : "false");
    item.querySelector(".ss-body").inert = !open;
  }

  list.addEventListener("click", function (e) {
    var head = e.target.closest(".ss-head");
    if (!head) return;
    var item = head.parentNode, open = !item.classList.contains("open");
    list.querySelectorAll(".ss-item.open").forEach(function (other) { setOpen(other, false); });
    setOpen(item, open);
    if (!open) return;
    var box = item.querySelector(".ss-inner");
    note(box, list.dataset.loading, "muted");
    send(item, { method: "GET" }).catch(function () { note(box, list.dataset.error, "ss-error"); });
  });

  list.addEventListener("submit", function (e) {
    e.preventDefault();
    var form = e.target, item = form.closest(".ss-item"), button = e.submitter;
    var action = button ? button.value : "save";
    if (action === "remove" && !window.confirm(button.dataset.confirm)) return;
    var body = new FormData(form);
    body.set("action", action);
    var buttons = form.querySelectorAll("button");
    buttons.forEach(function (b) { b.disabled = true; });
    send(item, { method: "POST", body: body }).catch(function () {
      buttons.forEach(function (b) { b.disabled = false; });
      var old = form.querySelector(".ss-error");
      if (old) old.remove();
      var p = document.createElement("p");
      p.className = "ss-error";
      p.textContent = list.dataset.error;
      form.appendChild(p);
    });
  });
})();
