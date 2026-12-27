// Oxide patch 25 (VENDORED.md): View % shows the game's own trainer AI.
// Upstream's evaluator is a sketch of three of the AI's flags. This sends what
// the page shows to the OxiDex (/api/battle, op "odds", calcodds.py), which
// answers from the simulator's copy of Oxide's AI, the one the Battle tab
// uses. The panel stays open and is worked out again after every calculation.
// platinum_ai_preview_ui.js still owns the button, the panel and the setting,
// and hands over in refresh() when window.OxideAiOdds.on() says so.
//
// The AI also reads things the page has no field for, so the panel has them:
// which turn it is, Trick Room, moves with no PP left, and whether either side
// is down to its last Pokemon. They go back to their own values when another
// trainer's Pokemon comes to the right side.
(function () {
  "use strict";
  var STATS = ["hp", "at", "df", "sa", "sd", "sp"];
  var TURNS = [["first", "First turn"], ["in", "Just sent out"], ["later", "Later turn"]];
  var panel = null, foeKey = "", asked = "", answer = null, busy = false;
  var own = fresh();

  // turn and room are null until picked by hand: until then the turn follows
  // the page and the room follows the fight.
  function fresh() { return { turn: null, room: null, spent: {}, last: { player: false, trainer: false } }; }

  function on() { return typeof TITLE !== "undefined" && TITLE === "Platinum Oxide"; }

  // The right side's set, which carries its trainer's id and its place in the
  // party (calc_trainers.py).
  function trainer() {
    var v = String($("#p2 input.set-selector").val() || ""), cut = v.indexOf(" (");
    var of = cut < 0 ? null : (typeof setdex !== "undefined" && setdex || {})[v.slice(0, cut)];
    var set = of && of[v.slice(cut + 2, -1)];
    if (!set || set.tr_id === undefined || set.tr_id === null) return null;
    return { key: v, tr_id: set.tr_id, sub_index: set.sub_index || 0 };
  }

  function side(sel) {
    var p = $(sel), mon = createPokemon(p), out = { ivs: {}, evs: {}, boosts: {}, moves: [] };
    var max = parseInt(p.find(".max-hp").first().text(), 10), hp = parseInt(p.find(".current-hp").first().val(), 10);
    out.species = mon.name;
    out.level = mon.level;
    out.nature = p.find(".nature").val();
    out.ability = p.find("select.ability").val();
    out.item = p.find("select.item").val();
    out.status = p.find("select.status").val();
    STATS.forEach(function (s) {
      out.ivs[s] = +p.find("." + s + " .ivs").val();
      out.evs[s] = +p.find("." + s + " .evs").val() || 0;
      if (s !== "hp") out.boosts[s] = +p.find("." + s + " .boost").val() || 0;
    });
    p.find("select.move-selector").each(function () { if (out.moves.length < 4) out.moves.push(this.value); });
    if (hp && hp < max) out.hp = hp;                     // left out at full HP
    return out;
  }

  function untouched(m) {
    return m.hp === undefined && m.status === "Healthy" && !STATS.some(function (s) { return m.boosts[s]; });
  }

  function field() {
    var is = function (id) { return $("#" + id).is(":checked"); };
    var half = function (x) {
      return { reflect: is("reflect" + x), light_screen: is("lightScreen" + x), aurora_veil: is("auroraVeil" + x),
               tailwind: is("tailwind" + x), rocks: is("sr" + x), seeded: is("leechSeed" + x),
               spikes: +$("input[name=spikes" + x + "]:checked").val() || 0 };
    };
    var f = { weather: $("input[name=weather]:checked").val() || "", gravity: is("gravity"),
              wonder_room: is("wonderroom"), magic_room: is("magicroom"), player: half("L"), trainer: half("R") };
    if (own.room !== null) f.trick_room = own.room;
    return f;
  }

  // The battle's first turn is the lead's, and a later Pokemon has just been
  // sent out, for as long as the page shows it unhurt.
  function turn(foe, me, tr) {
    if (own.turn) return own.turn;
    if (!untouched(foe)) return "later";
    if (tr.sub_index > 0) return "in";
    return untouched(me) ? "first" : "later";
  }

  function request() {
    var tr = trainer();
    if (!tr) return null;
    if (tr.key !== foeKey) { foeKey = tr.key; own = fresh(); answer = null; }
    var foe = side("#p2"), me = side("#p1"), t = turn(foe, me, tr);
    if (!me.species) return null;
    return { op: "odds", trainer: { tr_id: tr.tr_id, sub_index: tr.sub_index }, foe: foe, player: me, field: field(),
             first_turn: t === "first", just_in: t === "in", bench: own.last.player ? 0 : 5,
             trainer_last: own.last.trainer, spent: foe.moves.filter(function (m) { return own.spent[m]; }) };
  }

  function pct(p) {
    if (p > 0 && p < 0.005) return "under 1%";
    if (p > 0.995 && p < 1) return "over 99%";
    return Math.round(p * 100) + "%";
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function toggle(label, title, down, act) {
    var b = el("button", "oxide-odds-toggle", label);
    b.type = "button"; b.title = title;
    b.setAttribute("aria-pressed", down ? "true" : "false");
    b.addEventListener("click", function (ev) { ev.preventDefault(); act(); ask(); });
    return b;
  }

  function row(m, spent) {
    var d = el("details", "move-ai-preview-move"), s = el("summary"), sc = m.scores.map(function (x) { return x[0]; });
    var hi = Math.max.apply(null, sc), lo = Math.min.apply(null, sc);
    s.appendChild(el("span", "move-ai-preview-score", !sc.length ? "" : "Score " + (lo === hi ? lo : lo + " to " + hi)));
    s.appendChild(toggle("No PP", m.move + " has no PP left", spent, function () { own.spent[m.move] = !own.spent[m.move]; }));
    s.appendChild(el("span", "move-ai-preview-prob", pct(m.p)));
    s.title = m.move;
    d.appendChild(s);
    var list = el("div", "move-ai-preview-outcomes");
    m.scores.forEach(function (x) { list.appendChild(el("div", "", "Scores " + x[0] + ": " + pct(x[1]) + " of the time")); });
    d.appendChild(list);
    return d;
  }

  function show(req) {
    var foe = req && req.foe, note = !req ? (trainer() ? "Pick the player's Pokemon on the left side for the odds."
                                            : "Pick a trainer's Pokemon on the right side for its odds.")
      : answer && answer.error ? "No odds: " + answer.error + "." : !answer ? "Working out the odds..." : "";
    var open = panel.find("details").map(function () { return this.open; }).get(), box = panel.empty()[0];
    box.classList.add("oxide-odds");
    box.classList.toggle("oxide-odds-old", busy && !!answer);
    if (note) { box.appendChild(el("p", "oxide-odds-note", note)); panel.show(); return; }
    // One row beside each of the four moves on the right.
    foe.moves.forEach(function (name, i) {
      var m = answer.moves.filter(function (x) { return x.move === name; })[0];
      var r = m ? row(m, !!own.spent[name]) : el("div", "move-ai-preview-move oxide-odds-empty");
      if (m && open[i]) r.open = true;
      box.appendChild(r);
    });
    var rest = Object.keys(answer.other).filter(function (k) { return answer.other[k] >= 0.005; });
    if (rest.length) box.appendChild(el("p", "oxide-odds-note", "Otherwise: " + rest.map(function (k) {
      return k + " " + pct(answer.other[k]); }).join(", ")));
    var bar = el("div", "oxide-odds-bar"), pick = el("select"), now = req.first_turn ? "first" : req.just_in ? "in" : "later";
    TURNS.forEach(function (t) { var o = el("option", "", t[1]); o.value = t[0]; o.selected = t[0] === now; pick.appendChild(o); });
    pick.title = "Where the battle stands: some rules only count on its first turn, or on the turn a Pokemon comes in";
    pick.addEventListener("change", function () { own.turn = pick.value; ask(); });
    bar.appendChild(pick);
    bar.appendChild(toggle("Trick Room", "Trick Room is up", answer.trick_room, function () { own.room = !answer.trick_room; }));
    bar.appendChild(toggle("Player's last", "The player has no other Pokemon left", own.last.player,
                           function () { own.last.player = !own.last.player; }));
    bar.appendChild(toggle("Trainer's last", "The trainer has no other Pokemon left", own.last.trainer,
                           function () { own.last.trainer = !own.last.trainer; }));
    box.appendChild(bar);
    panel.show();
  }

  // One question at a time: when an answer comes, the page is read again, and
  // asked about again if it has changed since.
  function ask() {
    if (!PlatinumMoveAiPreviewUI.isOpen()) return;
    var req = request(), text = JSON.stringify(req);
    if (!req) { asked = ""; answer = null; show(null); return; }
    if (busy) return;
    if (text === asked && answer) { if (!panel.is(":visible")) show(req); return; }
    asked = text; busy = true;
    show(req);
    fetch("/api/battle", { method: "POST", headers: { "Content-Type": "application/json" }, body: text })
      .then(function (r) { return r.json(); })
      .catch(function () { asked = ""; return { error: "the OxiDex did not answer" }; })
      .then(function (out) {
        busy = false;
        answer = out;
        if (!PlatinumMoveAiPreviewUI.isOpen()) return;
        var now = request();
        if (JSON.stringify(now) === text) { answer = out; show(now); } else ask();
      });
  }

  window.OxideAiOdds = { on: on, refresh: function (box) { panel = box; ask(); } };
})();
