// Oxide patch 24 (VENDORED.md): tidying what the calculator carried over from
// the page it was built from. Loaded after upstream's scripts. Everything here does nothing under
// any title but "Platinum Oxide".
//
// 1. The ability and item lists are cut to the game's own (the data's
//    `includes`, the names an Oxide save stores). Upstream offers every
//    ability and item of every romhack it serves, mega stones and Z crystals
//    among them. A name is compared without spaces or punctuation, the option
//    in use always stays, and a list is cut again whenever the page refills it.
// 2. A settings heading with every switch under it hidden is hidden too.
// 3. With no Pokemon chosen on either side, one line says how to start.
// 4. The trainer AI chips no longer link to another engine's AI tutorial.
// Not touched: "SETDEX_BW is not defined", thrown once on a load that finds a
// box in storage. Upstream's ready handler reads the name before the data
// has declared it, and the page relies on that handler stopping there: with
// the name declared early, the trainer's side came up empty (tried 2026-12-23).

(function () {
  "use strict";
  var id = function (s) { return String(s).toLowerCase().replace(/[^a-z0-9]/g, ""); };
  // The game names its split abilities "As One 2" and "Embody Aspect 3";
  // upstream names the same ones by their owner, so these are kept by stem.
  var KEEP_STEMS = ["asone", "embodyaspect"];
  var game = null, busy = false;

  function isOxide() { return typeof TITLE !== "undefined" && TITLE === "Platinum Oxide"; }

  function gameNames() {
    if (game) return game;
    var inc = typeof backup_data !== "undefined" && backup_data && backup_data.includes;
    if (!inc || !inc.abilities || !inc.items) return null;
    game = { ability: new Set(inc.abilities.map(id)), item: new Set(inc.items.map(id)) };
    return game;
  }

  function trim(select, names) {
    var cut = 0;
    Array.prototype.slice.call(select.options).forEach(function (o) {
      var k = id(o.value);
      if (!k || o.selected || names.has(k)) return;
      if (KEEP_STEMS.some(function (s) { return k.indexOf(s) === 0; })) return;
      o.remove(); cut++;
    });
    return cut;
  }

  function trimAll() {
    var g = gameNames();
    if (!g || busy) return;
    busy = true;
    document.querySelectorAll("select.ability").forEach(function (s) { trim(s, g.ability); });
    document.querySelectorAll("select.item").forEach(function (s) { trim(s, g.item); });
    busy = false;
  }

  function emptySections() {
    document.querySelectorAll("#settings-menu .menu-section-header").forEach(function (h) {
      var shown = 0, e = h.nextElementSibling;
      while (e && !e.classList.contains("menu-section-header")) {
        if (e.classList.contains("menu-item") && getComputedStyle(e).display !== "none") shown++;
        e = e.nextElementSibling;
      }
      h.classList.toggle("oxide-empty-section", shown === 0);
    });
  }

  function startHint() {
    var hint = document.getElementById("oxide-start-hint");
    if (!hint) {
      var at = document.querySelector(".move-result-group");
      if (!at || !at.parentNode) return;
      hint = document.createElement("p");
      hint.id = "oxide-start-hint";
      hint.textContent = "No Pokemon chosen yet. Pick one in either box below, or bring in your own with Read .sav or Sync.";
      at.parentNode.insertBefore(hint, at);
    }
    var chosen = Array.prototype.some.call(document.querySelectorAll("input.set-selector"),
                                           function (x) { return x.value && x.value.trim(); });
    document.body.classList.toggle("oxide-nothing-chosen", !chosen);
  }

  function tidy() {
    if (!isOxide()) return;
    trimAll(); emptySections(); startHint();
    var a = document.querySelector("a > #ai-tags");
    if (a && a.parentNode.hasAttribute("href")) a.parentNode.removeAttribute("href");
  }

  document.addEventListener("DOMContentLoaded", function () {
    // The page fills its lists when the data lands and again on some changes,
    // so the tidy runs on a slow tick: cheap, and it never fights the page.
    setInterval(tidy, 700);
    document.addEventListener("change", function () { setTimeout(tidy, 0); }, true);
  });
})();
