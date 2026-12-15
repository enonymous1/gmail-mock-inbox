/* Light/Dark/Auto theme control.
   Stored value is the MODE (auto|light|dark), never the resolved
   theme. Auto is the default and follows the OS live. Loaded
   synchronously in <head> so the mode is set before first paint. */
(function () {
  "use strict";
  var KEY = "gmail-mock-theme-mode";
  var MODES = ["auto", "light", "dark"];
  var media = window.matchMedia("(prefers-color-scheme: dark)");

  function storedMode() {
    try {
      var value = window.localStorage.getItem(KEY);
      return MODES.indexOf(value) !== -1 ? value : "auto";
    } catch (err) {
      return "auto";
    }
  }

  function apply(mode) {
    var resolved = mode === "auto" ? (media.matches ? "dark" : "light") : mode;
    document.documentElement.dataset.themeMode = mode;
    document.documentElement.dataset.theme = resolved;
    var btn = document.getElementById("themeBtn");
    if (btn) {
      btn.querySelectorAll("[data-theme-icon]").forEach(function (icon) {
        icon.hidden = icon.getAttribute("data-theme-icon") !== mode;
      });
      btn.setAttribute("aria-label", "Theme: " + mode + ". Change theme");
      btn.title = "Theme: " + mode;
    }
    document.querySelectorAll(".theme-opt").forEach(function (opt) {
      opt.setAttribute(
        "aria-checked",
        opt.getAttribute("data-mode") === mode ? "true" : "false"
      );
    });
  }

  apply(storedMode());
  media.addEventListener("change", function () {
    if (storedMode() === "auto") apply("auto");
  });

  document.addEventListener("DOMContentLoaded", function () {
    apply(storedMode());
    var btn = document.getElementById("themeBtn");
    var menu = document.getElementById("themeMenu");
    if (!btn || !menu) return;
    function close() {
      menu.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    }
    btn.addEventListener("click", function () {
      var open = menu.hidden;
      menu.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        var current = menu.querySelector('[aria-checked="true"]');
        if (current) current.focus();
      }
    });
    menu.querySelectorAll(".theme-opt").forEach(function (opt) {
      opt.addEventListener("click", function () {
        var mode = opt.getAttribute("data-mode");
        try {
          window.localStorage.setItem(KEY, mode);
        } catch (err) { /* private mode: mode still applies this page */ }
        apply(mode);
        close();
        btn.focus();
      });
    });
    document.addEventListener("click", function (event) {
      if (!menu.hidden && !event.target.closest(".theme-wrap")) close();
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !menu.hidden) {
        close();
        btn.focus();
      }
    });

    /* Confirm before destructive demo actions (Reset, deletes). */
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.getAttribute("data-confirm"))) {
          event.preventDefault();
        }
      });
    });

    /* Bulk select: header checkbox mirrors row checkboxes + count. */
    var all = document.getElementById("selectAll");
    if (all) {
      var boxes = Array.prototype.slice.call(
        document.querySelectorAll('input[name="ids"]')
      );
      var count = document.getElementById("bulkCount");
      function sync() {
        var n = boxes.filter(function (b) { return b.checked; }).length;
        all.checked = n > 0 && n === boxes.length;
        all.indeterminate = n > 0 && n < boxes.length;
        if (count) count.textContent = n ? n + " selected" : "";
      }
      all.addEventListener("change", function () {
        boxes.forEach(function (b) { b.checked = all.checked; });
        sync();
      });
      boxes.forEach(function (b) { b.addEventListener("change", sync); });
      sync();
    }
  });
})();
