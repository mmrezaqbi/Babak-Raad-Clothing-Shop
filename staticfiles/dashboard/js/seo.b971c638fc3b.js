/* "SEO analysis": sends the form as it is now (without the files themselves) and shows the answer. */
(function () {
  "use strict";
  var box = document.querySelector(".seo-box"), form = document.querySelector("form.editform");
  if (!box || !form) return;
  var button = box.querySelector(".seo-run"), out = box.querySelector(".seo-result");

  function payload() {
    var data = new FormData();
    new FormData(form).forEach(function (value, name) {
      if (typeof value === "string") { data.append(name, value); return; }
      if (value && value.name) {          // a newly chosen file: only say that there is one
        var row = name.match(/^(inl\d+-\d+-)(.+)$/);
        data.append(row ? row[1] + "has_file:" + row[2] : "has_file:" + name, "1");
      }
    });
    return data;
  }

  button.addEventListener("click", function () {
    button.disabled = true;
    fetch(box.dataset.url, { method: "POST", body: payload(), credentials: "same-origin" })
      .then(function (r) {
        if (!r.ok || r.redirected) throw new Error(r.status);
        return r.text();
      })
      .then(function (html) { out.innerHTML = html; })
      .catch(function () { out.textContent = box.dataset.error; })
      .then(function () { button.disabled = false; });
  });
})();
