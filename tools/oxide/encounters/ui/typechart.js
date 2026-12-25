// The type chart, for reference from any page (Ian, 2026-12-25): a button in
// the top bar opens it over whatever is on screen. A page gets it by loading
// this file and putting a button with id "typesbtn" in its header. The chart
// itself comes from /api/types, which reads the engine's own table.
(() => {
  const CSS = `
/* The button reads as a link, like Live beside it, and stays lit while the chart is open. */
#typesbtn { font: inherit; cursor: pointer; color: var(--place-ink); background: none; border: 0; padding: 0;
  text-decoration: underline; text-decoration-color: var(--faint); text-underline-offset: 2px; }
#typesbtn:hover { text-decoration-color: currentColor; }
#typesbtn[aria-expanded="true"] { color: var(--mass); text-decoration-color: currentColor; }
#typechart { position: fixed; z-index: 60; right: 12px; background: var(--panel); color: var(--ink);
  border: 1px solid var(--rule); border-radius: 10px; box-shadow: 0 10px 40px var(--shadow);
  padding: 12px 14px 12px; max-width: calc(100vw - 24px); max-height: calc(100vh - 56px);
  overflow: auto;
  /* A cell is as big as the window's height allows, between a small and a large size. */
  --c: clamp(28px, calc((100vh - 204px) / 19), 46px); }
#typechart[hidden] { display: none; }
#typechart .tchead { display: flex; align-items: baseline; gap: 14px; margin-bottom: 8px; }
#typechart h2 { margin: 0; font-size: 17px; }
#typechart .tcsub { color: var(--dim); font-size: 14px; }
#typechart .tcclose { margin-left: auto; font: inherit; font-size: 14px; cursor: pointer; color: var(--dim);
  background: none; border: 1px solid var(--rule); border-radius: 6px; padding: 1px 8px; }
#typechart .tcclose:hover { color: var(--ink); border-color: var(--dim); }
#typechart table { border-collapse: separate; border-spacing: 2px; }
#typechart th, #typechart td { padding: 0; }
#typechart .ty { --t: var(--type-normal); display: block; color: var(--ink); font-weight: 600;
  border-radius: 5px; white-space: nowrap;
  background: color-mix(in srgb, var(--t) 34%, var(--panel));
  border: 1px solid color-mix(in srgb, var(--t) 65%, var(--panel)); }
#typechart th.row .ty { font-size: calc(var(--c) * .4); line-height: calc(var(--c) - 2px); padding: 0 calc(var(--c) * .26); text-align: left; }
#typechart th.col .ty { font-size: calc(var(--c) * .34); line-height: 1; width: var(--c); box-sizing: border-box;
  padding: calc(var(--c) * .2) 0; text-align: center; letter-spacing: .02em; }
#typechart td { width: var(--c); height: var(--c); text-align: center; border-radius: 5px;
  font: 600 calc(var(--c) * .46)/1 var(--mono); background: var(--sunken); color: var(--faint); }
#typechart td.x2 { background: color-mix(in srgb, var(--stat-4) 55%, var(--panel)); color: var(--ink); }
#typechart td.x05 { background: color-mix(in srgb, var(--stat-0) 50%, var(--panel)); color: var(--ink); }
#typechart td.x0 { background: light-dark(#2A3536, #060B0C); color: #E3EEED; }
#typechart .corner { font-size: 12.5px; font-weight: 400; color: var(--dim); text-align: left;
  line-height: 1.25; padding: 0 4px 2px 2px; vertical-align: bottom; }
/* The row and column under the pointer stay lit, the rest steps back. */
#typechart table.lit td:not(.on) { opacity: .38; }
#typechart table.lit th:not(.on) .ty { opacity: .45; }
#typechart .tckey { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 9px; font-size: 14px; color: var(--dim); }
#typechart .tckey span { display: inline-flex; align-items: center; gap: 6px; }
#typechart .tckey i { display: inline-block; width: 22px; height: 22px; border-radius: 5px; font: 600 13px/22px var(--mono);
  font-style: normal; text-align: center; }
@media (max-height: 900px) { #typechart { padding: 8px 10px; } #typechart .tchead { margin-bottom: 4px; }
  #typechart .tckey { margin-top: 5px; } }
`;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const name = t => t.charAt(0) + t.slice(1).toLowerCase();
  const MARK = { 2: ["x2", "2"], 0.5: ["x05", "\u00bd"], 0: ["x0", "0"] };
  let panel = null, loading = null;

  function draw(data) {
    const { types, chart } = data;
    const ty = (t, short) => `<span class="ty" style="--t: var(--type-${t.toLowerCase()})">${
      esc(short ? name(t).slice(0, 3) : name(t))}</span>`;
    const head = `<tr><th class="corner">Attacker down,<br>defender across</th>${
      types.map((d, j) => `<th class="col" data-c="${j}" title="${esc(name(d))} defending">${ty(d, true)}</th>`).join("")}</tr>`;
    const rows = types.map((a, i) => `<tr><th class="row" data-r="${i}" title="${esc(name(a))} attacking">${ty(a)}</th>${
      types.map((d, j) => {
        const m = (chart[a] || {})[d], [cls, text] = MARK[m] || ["", ""];
        const says = m === 0 ? "does nothing to" : m === 2 ? "is super effective on"
          : m === 0.5 ? "is not very effective on" : "hits";
        return `<td class="${cls}" data-r="${i}" data-c="${j}" title="${esc(name(a))} ${says} ${esc(name(d))}">${text}</td>`;
      }).join("")}</tr>`).join("");
    panel.innerHTML = `<div class="tchead"><h2>Type chart</h2>
        <span class="tcsub">From the game's own table</span>
        <button class="tcclose" title="Close (Esc)">Close</button></div>
      <table>${head}${rows}</table>
      <div class="tckey"><span><i class="x2" style="background: color-mix(in srgb, var(--stat-4) 55%, var(--panel)); color: var(--ink)">2</i>super effective</span>
        <span><i style="background: color-mix(in srgb, var(--stat-0) 50%, var(--panel)); color: var(--ink)">\u00bd</i>not very effective</span>
        <span><i style="background: light-dark(#2A3536, #060B0C); color: #E3EEED">0</i>no effect</span>
        <span><i style="background: var(--sunken)"></i>normal damage</span></div>`;
    const table = panel.querySelector("table");
    const light = (r, c) => {
      table.classList.toggle("lit", r != null || c != null);
      table.querySelectorAll(".on").forEach(e => e.classList.remove("on"));
      if (r != null) table.querySelectorAll(`[data-r="${r}"]`).forEach(e => e.classList.add("on"));
      if (c != null) table.querySelectorAll(`[data-c="${c}"]`).forEach(e => e.classList.add("on"));
    };
    table.addEventListener("mouseover", e => {
      const cell = e.target.closest("[data-r], [data-c]");
      if (cell) light(cell.dataset.r, cell.dataset.c);
    });
    table.addEventListener("mouseleave", () => light(null, null));
    panel.querySelector(".tcclose").onclick = () => show(false);
  }

  function show(on) {
    const btn = document.getElementById("typesbtn");
    if (!panel) {
      panel = document.createElement("div");
      panel.id = "typechart";
      panel.hidden = true;
      panel.setAttribute("role", "dialog");
      panel.setAttribute("aria-label", "Type chart");
      document.body.appendChild(panel);
    }
    if (on && !loading) {
      panel.innerHTML = `<p class="tcsub">Loading the chart.</p>`;
      loading = fetch("/api/types").then(r => r.json()).then(draw).catch(() => {
        loading = null;
        panel.innerHTML = `<p class="tcsub">The chart did not load. Is the OxiDex server running?</p>`;
      });
    }
    // Under the top bar, whatever height it has wrapped to.
    const bar = btn && btn.closest("header");
    const top = (bar ? bar.getBoundingClientRect().bottom : 44) + 6;
    panel.style.top = top + "px";
    panel.style.maxHeight = `calc(100vh - ${top + 6}px)`;
    panel.hidden = !on;
    if (btn) btn.setAttribute("aria-expanded", on ? "true" : "false");
  }

  function start() {
    const btn = document.getElementById("typesbtn");
    if (!btn) return;
    document.head.appendChild(Object.assign(document.createElement("style"), { textContent: CSS }));
    btn.setAttribute("aria-expanded", "false");
    btn.addEventListener("click", () => show(!panel || panel.hidden));
    // Esc closes it, and so does a click anywhere else on the page.
    document.addEventListener("keydown", e => {
      if (e.key === "Escape" && panel && !panel.hidden) { show(false); e.stopPropagation(); }
    }, true);
    document.addEventListener("mousedown", e => {
      if (panel && !panel.hidden && !panel.contains(e.target) && !btn.contains(e.target)) show(false);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
