// The copy of an official web page (web_page.py): marks the answer line where it stands on the page, and gives the
// explain/listen panel (unmochon_tooltip.js) a place that the website's own styles cannot change.
(function () {
  "use strict";
  const page = document.documentElement.dataset;
  let bn = true;
  try { bn = localStorage.getItem("unmochon-language") !== "en"; } catch (_) {}
  const host = document.createElement("div"), root = host.attachShadow({mode: "open"});
  ["/pdfjs/web/unmochon_tooltip.css", "/static/page.css"].forEach(href => {
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = href; root.append(css);
  });
  document.documentElement.append(host);
  window.unmochonRoot = root;

  // The line is compared without spaces and table bars, so it is found across tags and table cells.
  const plain = s => s.replace(/[\s|\u200b-\u200d]+/g, "");
  function mark(line) {
    const wanted = plain(line || "");
    if (wanted.length < 6) return null;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, n =>
      n.parentElement.closest("style,textarea,select,title") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT);
    const nodes = [], starts = [];
    let all = "";
    while (walker.nextNode()) { nodes.push(walker.currentNode); starts.push(all.length); all += plain(walker.currentNode.data); }
    const nodeAt = pos => { let i = starts.length - 1; while (starts[i] > pos) i--; return i; };
    let at = all.indexOf(wanted);
    for (let next = at; next >= 0; next = all.indexOf(wanted, next + 1)) {  // rather the text than the menu
      if (!nodes[nodeAt(next)].parentElement.closest("nav,header,footer")) { at = next; break; }
    }
    if (at < 0) return null;
    const marks = [], end = at + wanted.length;
    nodes.forEach((node, i) => {
      const length = plain(node.data).length, from = Math.max(at - starts[i], 0), to = Math.min(end - starts[i], length);
      if (from >= to) return;
      let seen = 0, first = -1, last = 0;  // back to positions in the text with its spaces
      for (let k = 0; k < node.data.length && seen < to; k++) {
        if (!plain(node.data[k])) continue;
        if (seen === from) first = k;
        seen++; last = k + 1;
      }
      const range = document.createRange(), box = document.createElement("mark");
      box.className = "unm-answer";
      range.setStart(node, first); range.setEnd(node, last); range.surroundContents(box);
      marks.push(box);
    });
    return marks[0] || null;
  }
  // The website's scripts do not run here, so a closed answer or a "loading" cover would stay as it is.
  function reveal(target) {
    for (let n = target.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      const css = getComputedStyle(n), set = (k, v) => n.style.setProperty(k, v, "important");
      if (css.display === "none") set("display", "block");
      if (css.visibility !== "visible") set("visibility", "visible");
      if (Number(css.opacity) < 0.1) set("opacity", "1");
      if (css.overflow !== "visible" && n.clientHeight < 4) { set("height", "auto"); set("max-height", "none"); }
    }
  }
  function uncover(target) {
    for (let i = 0; i < 5; i++) {
      let n = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
      while (n && n !== document.body && getComputedStyle(n).position !== "fixed") n = n.parentElement;
      if (!n || n === document.body || n === host || (target && n.contains(target))) return;
      const box = n.getBoundingClientRect();
      if (box.width < innerWidth * 0.7 || box.height < innerHeight * 0.7) return;
      n.remove();
    }
  }
  const asked = (location.hash.match(/[#&]quote=([^&]+)/) || [])[1];
  const found = mark(page.unmLine) || mark(asked && decodeURIComponent(asked));
  if (found) reveal(found);
  const show = () => { uncover(found); if (found) found.scrollIntoView({block: "center"}); };
  show();
  addEventListener("load", show);  // pictures and styles move the text

  const label = document.createElement("div"), link = document.createElement("a"), name = new URL(page.unmUrl).hostname.replace(/^www\./, "");
  label.className = "unm-copy";
  const when = new Date(page.unmChecked).toLocaleString(bn ? "bn-BD" : "en-GB", {dateStyle: "medium", timeStyle: "short"});
  label.append(bn ? `${name} পাতার কপি, পড়া হয়েছে ${when}। ` : `Copy of a page of ${name}, read ${when}. `);
  if (!found) label.append(bn ? "লাইনটি পাতায় চিহ্নিত করা যায়নি। " : "The line could not be marked on the page. ");
  link.href = page.unmUrl; link.target = "_blank"; link.rel = "noopener noreferrer"; link.textContent = bn ? "আসল ওয়েবসাইট ↗" : "Live website ↗";
  label.append(link);
  root.append(label);
}());
