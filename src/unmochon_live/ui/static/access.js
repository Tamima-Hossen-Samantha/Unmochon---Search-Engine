// Accessibility panel (as on the national portal): larger text, colours, links and titles marked, a line to read along, a calm page.
// Loaded in the head of every page: what was chosen is used before anything is drawn. Kept in this browser only.
(function () {
  "use strict";
  const KEY = "unmochon-access", html = document.documentElement, STEPS = [1, 1.15, 1.3, 1.5, 1.75];
  const OPTIONS = {  // class on <html>, see access.css
    mono: ["একরঙা", "Black and white"], cursor: ["বড় কার্সর", "Large cursor"],
    links: ["লিংক চিহ্নিত", "Mark links"], titles: ["শিরোনাম চিহ্নিত", "Mark titles"], guide: ["পড়ার গাইড", "Reading guide"],
    space: ["লাইনে বেশি ফাঁকা", "More space in text"], calm: ["শান্ত পাতা (নড়াচড়া ছাড়া)", "Calm page (nothing moves)"]
  };
  // Dark or light: used on every page. Nothing chosen: light.
  const THEME = "unmochon-theme", store = (key, value) => { try { localStorage.setItem(key, value); } catch (_) { /* only for this page */ } };
  const theme = () => { try { return localStorage.getItem(THEME) || (JSON.parse(localStorage.getItem(KEY)) || {}).invert && "dark"; } catch (_) { return null; } };
  function paint(name = theme()) { html.classList.toggle("dark", name === "dark"); }
  const isDark = () => html.classList.contains("dark");
  function useDark(on) { store(THEME, on ? "dark" : "light"); paint(on ? "dark" : "light"); dispatchEvent(new Event("unmochon-theme")); }
  window.unmochonTheme = {isDark, toggle: () => useDark(!isDark())};
  paint();
  const isPDF = location.pathname.endsWith("/viewer.html");
  const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (_) { return {}; } };
  let chosen = read();
  const size = () => STEPS[chosen.size] || 1;
  function apply() {
    Object.keys(OPTIONS).forEach(name => html.classList.toggle("acc-" + name, Boolean(chosen[name])));
    // The page grows; in a PDF only our explain panel does, the PDF has its own zoom.
    html.style.setProperty("--acc-page", isPDF ? 1 : size());
    html.classList.toggle("acc-narrow", !isPDF && innerWidth / size() < 1080);
    html.classList.toggle("acc-large", size() > 1.2);
    html.style.setProperty("--acc-panel", isPDF || html.dataset.unmUrl ? size() : 1);
  }
  function save() { store(KEY, JSON.stringify(chosen)); apply(); }
  apply();

  document.addEventListener("DOMContentLoaded", () => {
    const root = document.createElement("div"); root.className = "acc" + (document.querySelector("script[src*=unmochon_tooltip]") ? " acc-left" : "");
    root.innerHTML = '<button type="button" class="acc-open" aria-expanded="false" aria-controls="acc-panel"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
      + '<circle cx="12" cy="4.6" r="1.7"/><path d="M5 8.6c4.6 1.3 9.4 1.3 14 0M12 9.5v5M12 14.5l-3.2 6M12 14.5l3.2 6"/></svg></button>'
      + '<div class="acc-panel" id="acc-panel" role="dialog" hidden><div class="acc-head"><strong></strong><button type="button" class="acc-close">×</button></div>'
      + '<div class="acc-size"><button type="button" data-step="-1"></button><output></output><button type="button" data-step="1"></button></div>'
      + '<label><input type="checkbox" name="dark"><span></span></label>'
      + Object.keys(OPTIONS).map(name => `<label><input type="checkbox" name="${name}"><span></span></label>`).join("")
      + '<button type="button" class="acc-reset"></button></div>';
    const guide = document.createElement("div"); guide.className = "acc-line"; guide.setAttribute("aria-hidden", "true");
    html.append(root, guide);  // beside the body, so that the larger text does not move them
    const find = q => root.querySelector(q), open = find(".acc-open"), panel = find(".acc-panel");
    function show() {
      let bn = true;
      try { bn = localStorage.getItem("unmochon-language") !== "en"; } catch (_) { /* Bangla */ }
      const say = (b, e) => bn ? b : e;
      const title = say("এক্সেসিবিলিটি", "Accessibility");
      [open, panel].forEach(x => x.setAttribute("aria-label", title)); open.title = title + say(" (টেনে সরানো যায়)", " (drag to move)"); find("strong").textContent = title;
      find(".acc-close").setAttribute("aria-label", say("বন্ধ করুন", "Close"));
      find('[data-step="1"]').textContent = say("লেখা বড়", "Larger text"); find('[data-step="-1"]').textContent = say("লেখা ছোট", "Smaller text");
      find(".acc-reset").textContent = say("সব আগের মতো", "Reset all");
      find("output").textContent = Math.round(size() * 100).toLocaleString(bn ? "bn-BD" : "en") + "%";
      find('[data-step="-1"]').setAttribute("aria-disabled", String(!chosen.size));  // not "disabled": the keyboard would lose its place
      find('[data-step="1"]').setAttribute("aria-disabled", String(chosen.size === STEPS.length - 1));
      root.querySelectorAll("label").forEach(label => {
        const box = label.firstChild, words = OPTIONS[box.name] || ["গাঢ় মোড", "Dark mode"]; box.checked = box.name === "dark" ? isDark() : Boolean(chosen[box.name]); label.lastChild.textContent = say(...words);
      });
    }
    const toggle = on => { show(); panel.hidden = !on; open.setAttribute("aria-expanded", String(on)); (on ? find(".acc-close") : open).focus(); };
    // The button can be moved: with the mouse or finger, or with the arrow keys. The place is kept as a part of the window.
    const PLACE = "unmochon-access-place"; let place = null, grip = null, moved = false;
    try { place = JSON.parse(localStorage.getItem(PLACE)); } catch (_) { /* the usual corner */ }
    function settle() {
      if (!Array.isArray(place)) { root.style.cssText = ""; panel.style.maxHeight = ""; return; }
      place = place.map(v => Math.min(Math.max(Number(v) || 0, 0), 1));
      const x = 8 + place[0] * (innerWidth - 66), y = 8 + place[1] * (innerHeight - 66);
      root.style.cssText = `left:${x}px;top:${y}px;right:auto;bottom:auto`;
      root.classList.toggle("acc-left", x < innerWidth / 2); root.classList.toggle("acc-top", y < innerHeight / 2);
      panel.style.maxHeight = (y < innerHeight / 2 ? innerHeight - y - 80 : y - 30) + "px";
    }
    const put = (x, y) => { place = [(x - 8) / (innerWidth - 66), (y - 8) / (innerHeight - 66)]; settle(); };
    open.addEventListener("pointerdown", event => { const box = open.getBoundingClientRect(); grip = [event.clientX, event.clientY, box.left, box.top]; moved = false; open.setPointerCapture(event.pointerId); });
    open.addEventListener("pointermove", event => {
      if (!grip) return;
      const dx = event.clientX - grip[0], dy = event.clientY - grip[1];
      if (!moved && Math.hypot(dx, dy) < 6) return;
      moved = true; root.classList.add("moving"); put(grip[2] + dx, grip[3] + dy);
    });
    const drop = () => { if (moved) store(PLACE, JSON.stringify(place)); grip = null; root.classList.remove("moving"); };
    open.addEventListener("pointerup", drop); open.addEventListener("pointercancel", drop);
    open.addEventListener("keydown", event => {
      const step = {ArrowLeft: [-24, 0], ArrowRight: [24, 0], ArrowUp: [0, -24], ArrowDown: [0, 24]}[event.key];
      if (!step) return;
      event.preventDefault(); const box = open.getBoundingClientRect(); put(box.left + step[0], box.top + step[1]); store(PLACE, JSON.stringify(place));
    });
    addEventListener("resize", settle); settle();
    open.addEventListener("click", () => { if (moved) { moved = false; return; } toggle(panel.hidden); });
    find(".acc-close").addEventListener("click", () => toggle(false));
    document.addEventListener("keydown", event => { if (event.key === "Escape" && !panel.hidden) { event.stopPropagation(); toggle(false); } }, true);
    panel.addEventListener("change", event => {
      if (event.target.name === "dark") useDark(event.target.checked); else { chosen[event.target.name] = event.target.checked; save(); }
    });
    addEventListener("unmochon-theme", show);
    panel.addEventListener("click", event => {
      const step = Number(event.target.dataset.step);
      if (step) chosen.size = Math.min(Math.max((chosen.size || 0) + step, 0), STEPS.length - 1);
      else if (event.target.className === "acc-reset") { chosen = {}; place = null; store(PLACE, ""); try { localStorage.removeItem(THEME); } catch (_) { /* nothing kept */ } settle(); paint(null); dispatchEvent(new Event("unmochon-theme")); }
      else return;
      const app = window.PDFViewerApplication;
      if (isPDF && app && step) (step > 0 ? app.zoomIn : app.zoomOut).call(app);
      save(); show();
    });
    addEventListener("resize", apply);
    document.addEventListener("pointermove", event => { guide.style.top = event.clientY + "px"; }, {passive: true});
    addEventListener("storage", event => { if (event.key === THEME) { paint(); show(); } if (event.key === KEY) { chosen = read(); apply(); show(); } });  // chosen in another tab
    show();
  });
}());
