// Oxide patch 23 (the Battle tab's "Open in Calc"): a borrowed box. The OxiDex
// opens a second copy of this calculator, with borrow=1 in its address, on a
// box that is not the player's own: a reading's box, or a line's party. This
// gives that copy a storage of its own, held in memory, so nothing it shows or
// changes reaches the player's own box, party, frags or battle log, and the
// save's Sync leaves it alone (save_sync.js). It starts as a copy of the real
// storage, for the calculator's settings, with the box and party swapped.
// Loaded first, before any script reads the storage.
(function () {
  "use strict";
  if (new URLSearchParams(window.location.search).get("borrow") !== "1") return;
  var lent = null;
  try { lent = window.parent !== window ? window.parent.OXIDE_BORROW : null; } catch (e) { /* opened on its own */ }
  lent = lent || { sets: {}, party: [] };
  window.oxideBorrowed = true;

  var real = window.localStorage, THEME = "oxide-color-scheme";
  var own = Object.create(null);
  for (var i = 0; i < real.length; i++) own[real.key(i)] = real.getItem(real.key(i));
  // What belongs to the player's run, not to the calculator's settings.
  ["customsets", "encounters", "currentParty", "deadMons", "left", "right", "toDelete", "battlenotes", "states", "lastTid"].forEach(
    function (k) { delete own[k]; });
  own.customsets = JSON.stringify(lent.sets);
  own.currentParty = lent.party.join(",");
  if (lent.level) own.lvlCap = String(lent.level);

  var api = {
    getItem: function (k) {
      k = String(k);
      if (k === THEME) return real.getItem(k);            // the colour scheme stays shared
      return k in own ? own[k] : null;
    },
    setItem: function (k, v) {
      if (String(k) === THEME) real.setItem(k, v);
      else own[String(k)] = String(v);
    },
    removeItem: function (k) { delete own[String(k)]; },
    clear: function () { own = Object.create(null); },
    key: function (n) { return Object.keys(own)[n] || null; }
  };
  var store = new Proxy({}, {
    get: function (_t, k) {
      if (typeof k !== "string") return undefined;
      if (k === "length") return Object.keys(own).length;
      if (api.hasOwnProperty(k)) return api[k];
      return k in own ? own[k] : undefined;
    },
    set: function (_t, k, v) { api.setItem(k, v); return true; },
    has: function (_t, k) { return k in own || k in api; },
    deleteProperty: function (_t, k) { delete own[k]; return true; },
    ownKeys: function () { return Object.keys(own); },
    getOwnPropertyDescriptor: function (_t, k) {
      return k in own ? { value: own[k], writable: true, enumerable: true, configurable: true } : undefined;
    }
  });
  Object.defineProperty(window, "localStorage", { configurable: true, get: function () { return store; } });
})();
