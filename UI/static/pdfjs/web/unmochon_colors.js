// Highlight colour chosen by the reader. One setting for the results page, the reading page and the PDF viewer.
(function () {
  "use strict";
  const COLORS = {  // text background, the same colour for the see-through box on a PDF, Bangla name, English name
    yellow: ["#ffe88a", "255, 204, 0", "হলুদ", "Yellow"], green: ["#bdeeb9", "60, 200, 80", "সবুজ", "Green"],
    blue: ["#bfe0ff", "50, 150, 255", "নীল", "Blue"], pink: ["#ffcfe0", "255, 90, 150", "গোলাপি", "Pink"],
    orange: ["#ffd2a3", "255, 140, 30", "কমলা", "Orange"],
  };
  const get = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  function apply() {
    const chosen = COLORS[get("unmochon-highlight")] ? get("unmochon-highlight") : "yellow";
    document.documentElement.style.setProperty("--mark", COLORS[chosen][0]);
    document.documentElement.style.setProperty("--mark-rgb", COLORS[chosen][1]);
    document.querySelectorAll(".hl-swatch").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.color === chosen)));
  }
  window.unmochonColors = function (box) {
    if (!box || box.childElementCount) return;
    Object.keys(COLORS).forEach(key => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "hl-swatch"; b.dataset.color = key;
      b.style.backgroundColor = COLORS[key][0];
      b.title = COLORS[key][get("unmochon-language") === "en" ? 3 : 2];
      b.setAttribute("aria-label", b.title);
      b.addEventListener("click", () => { try { localStorage.setItem("unmochon-highlight", key); } catch (_) {} apply(); });
      box.appendChild(b);
    });
    setTimeout(apply);  // after the box is on the page
  };
  window.addEventListener("storage", apply);  // other open tabs change too
  apply();
  document.querySelectorAll(".hl-box").forEach(window.unmochonColors);
}());
