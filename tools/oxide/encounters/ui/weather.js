"use strict";
/* The weather or room a fight opens in, for the Trainers tab (index.html) and
   OxiDex Live (live.html), so it looks the same on both (Ian, 2026-12-26).
   The facts come from fightweather.py; this draws them. Each kind borrows the
   colour of the type it belongs to. */
const WX = {
  Rain: ["water", '<path d="M7 14h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 7.5 3.3 3.3 0 0 0 7 14z"/><path d="M8 17l-1 4M12.5 17l-1 4M17 17l-1 4"/>'],
  Sun: ["fire", '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.7 1.7M17.3 17.3L19 19M19 5l-1.7 1.7M6.7 17.3L5 19"/>'],
  Sand: ["rock", '<path d="M4 7h16M7 11h13M4 15h11M8 19h10"/>'],
  Hail: ["ice", '<path d="M12 2v20M3.3 7l17.4 10M20.7 7L3.3 17M9.5 3.5L12 6l2.5-2.5M9.5 20.5L12 18l2.5 2.5"/>'],
  Fog: ["ghost", '<path d="M3 8h18M5 12h14M3 16h18"/>'],
};
const WX_ROOM = ["psychic", '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="8.5" y="8.5" width="7" height="7" rx="1"/>'];

// What a fight opens in today: a few places have a day of the year with another weather.
function weatherOpens(w) {
  if (!w) return [];
  const now = new Date(), d = w.days;
  const today = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(" ")[now.getMonth()] + "_" + now.getDate();
  if (!d || !d.days.includes(today) || w.opens.some(o => o.from === "ability")) return w.opens;
  return w.opens.filter(o => o.from !== "place")
    .concat(d.kind ? [{ kind: d.kind, name: d.name, from: "place", why: `${d.where}, today` }] : []);
}

const wxChip = (o, short) => {
  const [type, icon] = WX[o.kind] || WX_ROOM;
  return `<span class="sky" style="--t: var(--type-${type})" title="${esc(`Opens in ${o.name}: ${o.why}`)}"><svg viewBox="0 0 24 24" aria-hidden="true" fill="none"
    stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${icon}</svg>${esc(o.name)}${short ? "" : `<small>${esc(o.why)}</small>`}</span>`;
};
const weatherChips = (w, short) => weatherOpens(w).map(o => wxChip(o, short)).join("");

// What the chips leave out: a weather replaced or due on some days, a lead
// that blocks it, and who can change it later.
function weatherNotes(w) {
  const d = w.days, when = d && (d.days.length < 3 ? d.text : `${d.days.length} days a year`);
  return [w.over && esc(`It replaces ${w.over.why}'s ${w.over.name.toLowerCase()}.`),
    d && `<span title="${esc(d.text)}">${esc(d.where)} is ${d.name ? "in " + esc(d.name.toLowerCase()) : "clear"} on ${esc(when)}.</span>`,
    w.quiet && `${esc(w.quiet)}'s ability holds off the effects of weather while it is out.`,
    w.later.length && `Can change it: ${esc([...new Set(w.later.map(l => `${l.who} (${l.how})`))].join(", "))}.`]
    .filter(Boolean).join(" ");
}

// The line at the top of a trainer's or a pair's page, "" when there is
// nothing to say. `beside` names the other trainer where a fight is one of two ways.
function weatherLine(w, beside) {
  const chips = w ? weatherChips(w) : "", notes = w ? weatherNotes(w) : "";
  if (!chips && !notes) return "";
  return `<p class="skyline"><b>Opens in${beside ? ` <span class="sub">${esc(beside)}</span>` : ""}</b> ${
    chips || "no weather"} <span class="sub">${notes}</span></p>`;
}
