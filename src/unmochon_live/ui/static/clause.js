// Reading page for results with no PDF: a stored clause or a passage of an official web page, in its
// place among its neighbours, with the answer line highlighted with the explanation/voice panel (unmochon_tooltip.js) opened automatically.
(function () {
  "use strict";
  const m = location.hash.match(/[#&]clause=([^&]+)/);
  if (!m) return;
  const id = decodeURIComponent(m[1]);
  const web = id.startsWith("WEB_");
  const qm = location.hash.match(/[#&]quote=([^&]+)/);
  const quote = qm ? decodeURIComponent(qm[1]) : "";
  let lang = "bn";
  try { if (localStorage.getItem("unmochon-language") === "en") lang = "en"; } catch (_) {}
  const T = lang === "bn"
    ? {brand: "উন্মোচন", page: "পৃষ্ঠা", note: "এই নথির পিডিএফ এখানে নেই; সূচিতে থাকা লেখা দেখানো হচ্ছে। চিহ্নিত অংশটি আপনার ফলাফলের ধারা।",
       webNote: "এটি সরকারি ওয়েবসাইটের লেখা। চিহ্নিত লাইনটি আপনার প্রশ্নের সবচেয়ে কাছাকাছি। পৃষ্ঠাটি পড়া হয়েছে: ",
       src: "সরকারি উৎসে দেখুন ↗", missing: "এই ধারাটি সূচিতে নেই।", title: "উন্মোচন | ধারা",
       ministries: {"Social Welfare": "সমাজকল্যাণ মন্ত্রণালয়", "Agriculture": "কৃষি মন্ত্রণালয়", "Disaster Management": "দুর্যোগ ব্যবস্থাপনা ও ত্রাণ মন্ত্রণালয়"}}
    : {brand: "Unmochon", page: "Page", note: "The PDF of this document is not available here; showing the indexed text. The highlighted part is your result.",
       webNote: "This text is from the official website. The highlighted line is the closest to your question. Page read on: ",
       src: "View on the official site ↗", missing: "This clause is not in the index.", title: "Unmochon | Clause",
       ministries: {"Social Welfare": "Ministry of Social Welfare", "Agriculture": "Ministry of Agriculture", "Disaster Management": "Ministry of Disaster Management and Relief"}};
  const digits = v => lang === "bn" ? String(v).replace(/[0-9]/g, d => "০১২৩৪৫৬৭৮৯"[d]) : String(v);
  const $ = id_ => document.getElementById(id_);
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  // One line of text; a table row ("a | b | c") becomes cells. The answer line is marked.
  function lineNode(line) {
    const row = line.includes(" | ");
    const p = el(row ? "div" : "p", row ? "cv-row" : "cv-line");
    const at = quote ? line.indexOf(quote) : -1;
    if (row) { line.split(" | ").forEach(c => p.append(el("span", "cv-cell", c))); if (at >= 0) p.classList.add("cv-answer"); }
    else if (at >= 0) p.append(line.slice(0, at), el("mark", "cv-answer", quote), line.slice(at + quote.length));
    else p.textContent = line;
    return p;
  }
  function safeURL(raw) { try { const u = new URL(raw); return ["http:", "https:"].includes(u.protocol) && !u.username ? u.href : null; } catch (_) { return null; } }
  document.documentElement.lang = lang;
  document.title = T.title;
  window.addEventListener("DOMContentLoaded", async () => {
    $("cv-brand").textContent = T.brand;
    try {
      const r = await fetch("/ui/clause/" + encodeURIComponent(id) + "?context=" + (web ? 3 : 2), {credentials: "same-origin"});
      if (!r.ok) throw Object.assign(new Error("HTTP " + r.status), {status: r.status});
      const c = await r.json();
      $("cv-meta").textContent = [T.ministries[c.ministry] || c.ministry, c.page ? T.page + " " + digits(c.page) : ""].filter(Boolean).join(" · ");
      $("cv-title").textContent = c.title || c.doc_id || "";
      $("cv-note").textContent = web ? T.webNote + new Date(c.checked_at).toLocaleString(lang === "bn" ? "bn-BD" : "en-GB") : T.note;
      const doc = $("cv-doc");
      let target = null;
      (c.context && c.context.length ? c.context : [{clause_id: id, text: c.text, target: true}]).forEach(x => {
        const p = el("div", "cv-clause" + (x.target ? " cv-target" : ""));
        (x.lines || [x.text]).forEach(line => p.append(lineNode(line)));
        if (x.target) { p.id = "target"; target = p; }
        doc.append(p);
      });
      const answer = target && target.querySelector(".cv-answer");
      if (answer) target.classList.add("cv-has-answer");  // mark only that line, not the whole passage
      if (target) (answer || target).scrollIntoView({block: "center"});
      const src = safeURL(c.source_url);
      if (src) { const a = el("a", null, T.src); a.href = src; a.target = "_blank"; a.rel = "noopener noreferrer"; $("cv-links").append(a); }
    } catch (e) {
      $("cv-doc").append(el("p", "cv-error", e.status === 404 ? T.missing : "Error: " + e.message));
    }
  });
}());
