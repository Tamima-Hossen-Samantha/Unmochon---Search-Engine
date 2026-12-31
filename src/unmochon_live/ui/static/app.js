// Original Unmochon visual shell, connected to the existing v1 orchestration data.
// Browser sessions and CSRF protect requests; the API key never lives in this file.
(function () {
  "use strict";
  let language = "bn";
  let lastResult = null;
  let activeController = null;
  let researchPoll = null;
  let researchJob = null;
  const labels = {
    bn: {
      loading: "অনুসন্ধান চলছে...", rag: "নথিভিত্তিক অনুসন্ধান", live: "সরকারি ওয়েব অনুসন্ধান", clarify: "আরও তথ্য প্রয়োজন",
      EVIDENCE_FOUND: "উৎসের তথ্য পাওয়া গেছে", UNAVAILABLE: "সরকারি উৎস এখন পড়া যায়নি",
      NEEDS_VERIFICATION: "আরও যাচাই প্রয়োজন", CLARIFICATION_REQUIRED: "একটি service বেছে প্রশ্ন করুন",
      foundNote: "এগুলো উৎসের প্রাসঙ্গিক উদ্ধৃতি। আপনার ক্ষেত্রে প্রযোজ্য শর্ত মূল উৎসে মিলিয়ে দেখুন।",
      unavailableNote: "সরকারি ওয়েবসাইট থেকে যাচাইযোগ্য তথ্য পড়া যায়নি। আবার চেষ্টা করুন; এটিকে সফল উত্তর ধরা হচ্ছে না।",
      verifyNote: "প্রশ্নের সম্পূর্ণ উত্তর যাচাই করার মতো তথ্য পাওয়া যায়নি।",
      closeNote: "নিচের লেখাগুলো প্রশ্নের সবচেয়ে কাছাকাছি, তবে এগুলোই উত্তর কি না নিশ্চিত হওয়া যায়নি। পড়ে মিলিয়ে নিন।",
      clause: "সংরক্ষিত নথি", web: "সরকারি ওয়েব পৃষ্ঠা", original: "সম্পূর্ণ মূল লেখা", source: "উৎসের লিংক খুলুন ↗",
      published: "প্রকাশকাল", checked: "সরকারি উৎস পড়ার সময়", page: "পৃষ্ঠা", unknown: "উল্লেখ নেই",
      notChecked: "এই নথির সর্বশেষ সংস্করণ live যাচাই করা হয়নি।",
      fetched: "পৃষ্ঠা পড়া হয়েছে; সর্বশেষ কার্যকর সংস্করণ নিশ্চিত করা হয়নি।",
      candidate: "সম্পর্কিত সংরক্ষিত উদ্ধৃতি — প্রশ্নের পর্যাপ্ততা / freshness নিশ্চিত নয়।",
      diagnostics: "অনুসন্ধানের বিবরণ", backend: "Backend", baseline: "BM25 baseline · original hybrid retriever নয়",
      slow: "১০ মিনিটের বেশি সময় লেগেছে, তাই থামানো হয়েছে। আবার চেষ্টা করুন।", elapsed: "সময়", error: "অনুসন্ধানে সমস্যা হয়েছে। Server চলছে কি না দেখুন এবং আবার চেষ্টা করুন।",
      retry: "আবার চেষ্টা করুন", signIn: "এই deployment-এ প্রবেশ করতে access key দিন।",
      wrongKey: "Access key সঠিক নয়।", invalid: "২ থেকে ২০০০ অক্ষরের একটি প্রশ্ন লিখুন।",
      expired: "Browser session শেষ হয়েছে। Page reload করে আবার চেষ্টা করুন।",
      rate: "Server এখন ব্যস্ত। কিছুক্ষণ পরে আবার চেষ্টা করুন।",
      models: "AI model-এর কম্পিউটারের (Colab) সঙ্গে সংযোগ নেই। Colab-এর ট্যাবটি দেখুন, তারপর আবার চেষ্টা করুন।"
    },
    en: {
      loading: "Searching...", rag: "Indexed policy search", live: "Official web search", clarify: "More context needed",
      EVIDENCE_FOUND: "Source evidence found", UNAVAILABLE: "Official source unavailable",
      NEEDS_VERIFICATION: "Verification needed", CLARIFICATION_REQUIRED: "Choose one service",
      foundNote: "These are relevant source excerpts. Check the original source for conditions that apply to you.",
      unavailableNote: "Official pages could not be read. Please retry; this is not a successful service answer.",
      verifyNote: "There is not enough evidence to verify a complete answer.",
      closeNote: "The passages below are the closest ones, but it is not certain that they answer the question. Please read them.",
      clause: "Stored policy document", web: "Official web page", original: "Full original text", source: "Open source ↗",
      published: "Published", checked: "Official page read at", page: "Page", unknown: "Not recorded",
      notChecked: "The latest version of this stored document has not been verified live.",
      fetched: "Page fetched; latest effective version not established.",
      candidate: "Related stored candidate — sufficiency / freshness not established.",
      diagnostics: "Search details", backend: "Backend", baseline: "BM25 baseline · not the original hybrid retriever",
      slow: "This took longer than 10 minutes and was stopped. Please retry.",
      elapsed: "Time", error: "Search failed. Check that the server is running and retry.",
      retry: "Retry", signIn: "Sign in to this deployment with its access key.",
      wrongKey: "Incorrect access key.", invalid: "Enter a question between 2 and 2000 characters.",
      expired: "Browser session expired. Reload this page and retry.", rate: "The server is busy. Please retry shortly.",
      models: "The computer that runs the AI models (Colab) is not connected. Check the Colab tab, then retry."
    }
  };
  const text = (key) => labels[language][key] || key;
  const debugMode = () => new URLSearchParams(location.search).get("debug") === "1";
  function escapeHTML(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c]));
  }
  function csrf() { return document.querySelector('meta[name="ui-csrf"]').content; }
  function safeURL(raw) {
    try {
      const url = new URL(raw);
      if (!raw || !["https:", "http:"].includes(url.protocol) || url.username || url.password) return null;
      return url.href;
    } catch (_) { return null; }
  }
  function dateText(value) {
    if (!value) return text("unknown");
    if (!String(value).includes("T")) return String(value);
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString(language === "bn" ? "bn-BD" : "en-GB");
  }
  function excerpt(evidence, question) {
    const raw = evidence.text || "";
    if (/বয়স|বয়স|\bage\b/i.test(question)) {
      const lines = raw.split("\n");
      const index = lines.findIndex(line => /বয়স|বয়স|\bage\b/i.test(line));
      if (index >= 0) return lines.slice(Math.max(0, index - 1), index + 2).join("\n").slice(0, 1600);
    }
    return raw.length > 1000 ? raw.slice(0, 1000) + "…" : raw;
  }
  function viewerURL(raw) {
    if (!raw) return null;
    try {
      const url = new URL(raw, location.origin);
      return url.origin === location.origin && url.pathname === "/pdfjs/web/viewer.html" ? url.href : null;
    } catch (_) { return null; }
  }
  function sourceViewer(evidence) {
    const internal = viewerURL(evidence.viewer_url);
    if (internal) return internal;
    // Official web page: the page itself with the answer line marked and the explain/listen panel on it.
    if (/^WEB_/.test(evidence.id || "")) return "/ui/page/" + encodeURIComponent(evidence.id);
    const source = safeURL(evidence.source_url);
    // Official PDF on a government site: open it in OUR viewer (fetched by the server for this
    // clause) so it shows the highlight and the panel instead of downloading.
    if (source && /\.pdf(?:[?#]|$)/i.test(source) && evidence.source_kind !== "official_web" && evidence.id) {
      const file = "/ui/clause/" + encodeURIComponent(evidence.id) + "/source";
      return "/pdfjs/web/viewer.html?file=" + encodeURIComponent(file) + (Number(evidence.page) > 0 ? "#page=" + Number(evidence.page) : "");
    }
    return null;
  }
  // ---------- compact result rows (source line, title link, 2-3 line snippet)
  const MINISTRIES = {
    "Social Welfare": {logo: "/logo/ministry_sw.png", bn: "সমাজকল্যাণ মন্ত্রণালয়", en: "Ministry of Social Welfare"},
    "Agriculture": {logo: "/logo/ministry_ag.png", bn: "কৃষি মন্ত্রণালয়", en: "Ministry of Agriculture"},
    "Disaster Management": {logo: "/logo/ministry_dm.png", bn: "দুর্যোগ ব্যবস্থাপনা ও ত্রাণ মন্ত্রণালয়", en: "Ministry of Disaster Management and Relief"}
  };
  const MINISTRY_CODES = {SW: "Social Welfare", AG: "Agriculture", DM: "Disaster Management"};
  function ministryInfo(evidence) {
    const raw = evidence.ministry || (evidence.metadata && evidence.metadata.ministry) || "";
    const code = String(evidence.document_id || evidence.id || "").split("_")[0].toUpperCase();
    return MINISTRIES[raw] || MINISTRIES[MINISTRY_CODES[raw]] || MINISTRIES[MINISTRY_CODES[code]] || null;
  }
  const DOC_TYPES = [
    [/gazette/i, "সরকারি গেজেট", "Gazette"], [/circular/i, "পরিপত্র", "Circular"], [/(?:^|_)(?:law|act)(?:_|$)/i, "আইন", "Act"],
    [/rules?(?:_|$)/i, "বিধিমালা", "Rules"], [/guideline|manual/i, "নির্দেশিকা", "Guideline"], [/polic(?:y|ies)/i, "নীতিমালা", "Policy"],
    [/notice|notification/i, "প্রজ্ঞাপন", "Notification"], [/order|_GR_/i, "সরকারি আদেশ", "Order"], [/budget/i, "বাজেট", "Budget"],
    [/report/i, "প্রতিবেদন", "Report"], [/project/i, "প্রকল্প দলিল", "Project document"]
  ];
  function docType(evidence) {
    const id = String(evidence.document_id || evidence.id || "");
    const hit = DOC_TYPES.find(([re]) => re.test(id));
    return hit ? hit[language === "bn" ? 1 : 2] : (language === "bn" ? "সরকারি নথি" : "Government document");
  }
  const bnDigits = value => language === "bn" ? String(value).replace(/[0-9]/g, d => "০১২৩৪৫৬৭৮৯"[d]) : String(value);
  const BOILERPLATE = /শেষ হাল-?নাগাদ|last updated|কনটেন্ট\s*:|^পাতা$|^content\s*:/i;
  function lastUpdated(raw) {
    const m = String(raw || "").match(/(?:শেষ হাল-?নাগাদ করা হয়েছে|last updated)\s*[:：]\s*([^\n]+)/i);
    return m ? m[1].trim() : null;
  }
  function sentences(raw) {
    return String(raw || "").split(/(?<=[।?!.;])\s+|\n+/).map(x => x.trim())
      .filter(x => x.length > 12 && !BOILERPLATE.test(x));
  }
  const wholeQuestion = data => [data.question, data.translated].filter(Boolean).join(" ");  // an English question also in Bangla, like the clauses
  function snippetFor(evidence, question) {
    // Literal source sentences only; never a generated paraphrase on the results page.
    const all = sentences(evidence.text);
    if (!all.length) return String(evidence.text || "").slice(0, 280);
    const plain = x => String(x || "").normalize("NFC").toLowerCase();  // য় can be stored as one character or as two
    const terms = plain(question).split(/[\s,।?!.]+/).filter(w => w.length > 1);
    const score = x => terms.reduce((n, w) => n + (plain(x).includes(w) ? 1 : 0), 0);
    let best = all.indexOf(evidence.answer_line);  // chosen by the reranker (original.py); without it, the line with the most words of the question
    if (best < 0) best = all.reduce((top, x, i) => score(x) > score(all[top]) ? i : top, 0);
    // Show the whole policy line: walk back to the sentence that starts the item ("(খ) বয়স: …"),
    // stopping at the end of the previous item (";").
    // Cut out of the text as it stands, with the very short sentences that sentences() leaves out: the PDF looks for exactly this.
    const raw = String(evidence.text), at = [];
    all.forEach((x, i) => at.push(raw.indexOf(x, i ? at[i - 1] + all[i - 1].length : 0)));
    // "৩। যোগ্যতা": the number of an item is cut off as a sentence of its own; it belongs to the line after it.
    const numbered = at.map(from => (raw.slice(0, from).match(/(?:^|\s)(\(?[০-৯0-9]{1,3}[।.:)]\s*)$/) || ["", ""])[1].length);
    let first = best;
    while (first > 0 && best - first < 2 && !numbered[first] && !ITEM_START.test(all[first]) && !/;\s*$/.test(all[first - 1])) first--;
    const cut = (from, to) => {
      const piece = raw.slice(at[from] - numbered[from], at[to] + all[to].length).replace(/\s+/g, " ");
      return BOILERPLATE.test(piece) ? all.slice(from, to + 1).join(" ") : piece;
    };
    let out = cut(first, best);
    if (out.length < 140 && all[best + 1] && (endsInHeading(out) || !ITEM_START.test(all[best + 1]) && !/;\s*$/.test(all[best]))) out = cut(first, best + 1);
    return out.length > 320 ? out.slice(0, 320) + "…" : out;
  }
  function hostOf(raw) { try { return new URL(raw).hostname.replace(/^www\./, ""); } catch (_) { return ""; } }
  function textFragmentURL(source, snippet, fullText) {
    // Browser text fragments (#:~:text=) scroll to and highlight quoted text on a web page.
    // Two directives: the WHOLE clause (start…end words) and, as a fallback, the best sentence.
    // The browser highlights whichever matches the live page; unsupported browsers just open it.
    if (!source || /\.pdf(?:[?#]|$)/i.test(source) || !snippet) return source;
    const enc = w => encodeURIComponent(w).replace(/-/g, "%2D").replace(/,/g, "%2C").replace(/&/g, "%26");
    const clean = t => String(t || "").replace(/…$/, "").replace(/^\s*(?:\(?[০-৯0-9a-zক-ঙ]{1,3}[).।:]\s*)+/, "").trim();
    const directive = t => {
      const w = clean(t).split(/\s+/).filter(Boolean);
      if (w.length < 3) return null;
      return w.length <= 8 ? enc(w.join(" ")) : enc(w.slice(0, 4).join(" ")) + "," + enc(w.slice(-3).join(" "));
    };
    const parts = [];
    const whole = String(fullText || "").replace(/\s+/g, " ").trim();
    if (whole && whole.split(" ").length <= 45) parts.push(directive(whole));
    // the shown line (start…end words), then its last sentence alone as a fallback
    const line = snippet.replace(/…$/, "");
    parts.push(directive(line));
    const sents = line.split(/(?<=[।?!;])\s+/).filter(x => x.trim().length > 12);
    if (sents.length > 1) parts.push(directive(sents[sents.length - 1]));
    const uniq = [...new Set(parts.filter(Boolean))];
    return uniq.length ? source.split("#")[0] + "#:~:" + uniq.map(d => "text=" + d).join("&") : source;
  }
  function idmSafe(viewer) {
    // Download managers (e.g. IDM) grab any request ending in ".pdf", so PDF.js never receives the
    // file. Local PDFs are therefore loaded from /ui/doc/<base64 path>, which has no .pdf in it.
    try {
      const u = new URL(viewer, location.origin);
      const f = u.searchParams.get("file") || "";
      if (f.startsWith("/pdf/")) {
        const rel = decodeURIComponent(f.slice(5));
        const b64 = btoa(unescape(encodeURIComponent(rel))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
        u.searchParams.set("file", "/ui/doc/" + b64);
        return u.pathname + u.search + u.hash;
      }
    } catch (_) { /* keep as is */ }
    return viewer;
  }
  function withClause(viewer, evidence, quote) {
    if (!viewer || !evidence.id) return viewer;
    viewer = idmSafe(viewer);
    const [base, hash = ""] = viewer.split("#");
    // keep page=…, set our clause and answer sentence; drop the old word-by-word &search=
    const keep = hash.split("&").filter(x => x && !/^(clause|quote|search|highlight)=/.test(x));
    const q = String(quote || "").replace(/…$/, "").trim();
    keep.push("clause=" + encodeURIComponent(evidence.id));
    if (q.length >= 8) keep.push("quote=" + encodeURIComponent(q.slice(0, /^WEB_/.test(evidence.id) ? 400 : 220)));
    return base + "#" + keep.join("&");
  }
  const ITEM_START = /^\s*(?:\(?[০-৯0-9]{1,3}[).।:]|\(?[ক-হa-z][).]|[-•▪])/;
  // A clause can end with the heading of the next one ("১১. যোগ্যতা ও শর্তাবলী :"): show the lines that follow it on the same page.
  const endsInHeading = t => /[:：]\s*[-–]?\s*$/.test(t);
  async function addNextLines(p) {
    try {
      const r = await fetch("/ui/clause/" + encodeURIComponent(p.dataset.heading) + "?context=3", {credentials: "same-origin"});
      if (!r.ok) return;
      const c = await r.json(), at = c.context.findIndex(x => x.target);
      const next = c.context.slice(at + 1).filter(x => x.page === c.page).map(x => x.text.trim()).join("\n");
      if (next) { const more = document.createElement("span"); more.className = "res-next"; more.textContent = next.length > 420 ? next.slice(0, 420) + "…" : next; p.append(more); }
    } catch (_) { /* the heading stays alone */ }
  }
  // A table row is stored as "a | b | c"; show it as separate cells.
  const cells = line => line.split(" | ").map(c => `<span class="res-cell">${escapeHTML(c)}</span>`).join("");
  const lineHTML = line => line.includes(" | ") ? cells(line) : escapeHTML(line);
  const longestCell = line => line.split(" | ").reduce((a, b) => b.length > a.length ? b : a, "");
  function markLine(raw, line) {
    const full = String(raw || ""), at = line ? full.indexOf(line) : -1;
    if (at < 0) return escapeHTML(full);
    return escapeHTML(full.slice(0, at)) + `<mark>${escapeHTML(line)}</mark>` + escapeHTML(full.slice(at + line.length));
  }
  function webExcerpt(raw, line) {
    // the heading of the passage, the line that answers, and what follows it when the line is short
    const full = String(raw || ""), at = full.indexOf(line);
    const heading = full.split("\n")[0];
    const next = at >= 0 && line.length < 160 && !line.includes(" | ") ? full.slice(at + line.length).trim().split("\n")[0] : "";
    return `<div class="res-snippet res-web">${at > 0 && heading.length < 120 && !line.includes(heading) ? `<p class="res-heading">${escapeHTML(heading)}</p>` : ""}<p><mark>${lineHTML(line)}</mark>${next ? ` ${escapeHTML(next.length > 180 ? next.slice(0, 180) + "…" : next)}` : ""}</p></div>`;
  }
  const WEB_ICON = '<span class="res-icon res-icon-web" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10 12 5l8 5M5.5 10v8M10 10v8M14 10v8M18.5 10v8M4 19h16"/></svg></span>';
  // A newer document says that this one is cancelled (confirmed by a person, see cancelled.py).
  function cancelledNotice(c, question) {
    if (!c) return "";
    const bn = language === "bn";
    const link = withClause(viewerURL(c.viewer_url) || "/static/clause.html", {id: c.new_clause}, c.line);
    const now = c.now ? snippetFor(c.now, question) : "";
    const button = (href, label) => `<a class="res-btn" href="${escapeHTML(href)}" target="_blank" rel="noopener noreferrer">${label}</a>`;
    return `<div class="res-cancelled" role="note">
        <p><strong>${bn ? "এই নথিটি বাতিল হয়েছে।" : "This document has been cancelled."}</strong> ${bn ? "নতুন নথি" : "Newer document"}: ${escapeHTML(c.new_title || c.new_doc)}</p>
        ${c.again ? "" : `<blockquote lang="bn">${escapeHTML(c.line)}</blockquote>
        ${c.now ? `<p><strong>${bn ? "নতুন নথিতে যা আছে" : "What the newer document says"}</strong> (${escapeHTML(text("page") + " " + bnDigits(c.now.page))})</p>
        <blockquote lang="bn">${escapeHTML(now)}</blockquote>
        ${button(withClause(viewerURL(c.now.viewer_url) || "/static/clause.html", c.now, now), bn ? "নতুন নিয়মটি দেখুন" : "See the newer rule")}` : ""}
        ${button(link, bn ? "বাতিলের লাইনটি দেখুন" : "See the cancelling line")}`}
      </div>`;
  }
  // How a rule changed between the editions of its policy (every change was checked by a person, see history.py).
  const UNITS_EN = {"টাকা": "taka", "বছর": "years", "মাস": "months", "সপ্তাহ": "weeks", "দিন": "days", "কর্মদিবস": "working days", "ঘণ্টা": "hours", "মিনিট": "minutes",
    "জন": "people", "শতাংশ": "percent", "কেজি": "kg", "মেট্রিক টন": "metric tons", "একর": "acres", "ফুট": "feet", "মিটার": "metres", "কিলোমিটার": "km", "টি": "", "কপি": "copies"};
  const amount = (value, unit) => bnDigits(Number(value).toLocaleString("en-IN")) + " " + (language === "bn" ? unit : UNITS_EN[unit] ?? unit);
  function editionNote(evidence) {
    const h = evidence.history;
    if (!h || !h.newer || evidence.cancelled) return "";  // the cancelled notice says it already
    return `<p class="res-edition">${escapeHTML(language === "bn" ? `এটি আগের সংস্করণ (${h.when.bn})। আমাদের সংগ্রহে নতুন সংস্করণ আছে: ${h.newer.bn}।`
      : `This is an earlier edition (${h.when.en}). We have a newer one: ${h.newer.en}.`)}</p>`;
  }
  const newTab = (x, quote, inside, css = "") => `<a${css} href="${escapeHTML(withClause(viewerURL(x.viewer_url) || "/static/clause.html", x, quote))}" target="_blank" rel="noopener noreferrer">${inside}</a>`;
  function ruleSteps(steps, year) {  // the editions side by side; each one opens its PDF at that line
    const bn = language === "bn";
    return `<ol class="res-steps">${steps.map(s => `<li${s.latest ? ' class="is-latest"' : ""}>${newTab(s, s.line,
      `<small>${escapeHTML(s.when[language])}${s.latest ? ` · ${bn ? "সর্বশেষ" : "latest"}` : ""}${s.then ? ` · ${bn ? bnDigits(year) + " সালে এটি ছিল" : "in use in " + year}` : ""}</small>
      <b>${escapeHTML(s.values.map(v => amount(...v)).join(", "))}</b><span lang="bn">${escapeHTML(s.line)}</span>`)}</li>`).join("")}</ol>`;
  }
  function rateSteps(rates) {
    const bn = language === "bn";
    return `<p><strong>${bn ? "মাসিক ভাতা, কোন অর্থবছর থেকে কত" : "Monthly amount, from which fiscal year"}</strong></p>
      <ol class="res-rates">${rates.steps.map(([year, rate]) => `<li><small>${bnDigits(year)}</small> <b>${amount(rate, "টাকা")}</b></li>`).join("")}</ol>
      ${newTab(rates, "", bn ? "টেবিলটি দেখুন" : "See the table", ' class="res-btn"')}`;
  }
  function historyBox(h, question) {
    if (!h || !h.policy || !(h.shown.length || h.more.length || h.rates || h.others.length)) return "";
    const bn = language === "bn", rule = steps => ruleSteps(steps, h.asked);
    const title = h.same_rule ? (bn ? "এই নিয়মটি বদলেছে" : "This rule has changed") : (bn ? "এই নীতিমালায় যা বদলেছে" : "What changed in this policy");
    const other = o => `<p><strong>${bn ? `${o.when.bn} সংস্করণে যা আছে` : `What the ${o.when.en} edition says`}</strong> (${escapeHTML(text("page") + " " + bnDigits(o.page))})</p>
      <blockquote lang="bn">${escapeHTML(snippetFor(o, question))}</blockquote>${newTab(o, snippetFor(o, question), bn ? "পিডিএফে দেখুন" : "Open PDF", ' class="res-btn"')}`;
    return `<section class="res-history">
        ${h.shown.length ? `<p><strong>${title}</strong></p>${h.shown.map(rule).join("")}` : ""}${h.rates ? rateSteps(h.rates) : ""}${h.others.map(other).join("")}
        ${h.more.length ? `<details class="res-more"><summary>${bn ? `এই নীতিমালার আরও ${bnDigits(h.more.length)}টি পরিবর্তন` : `${h.more.length} more ${h.more.length > 1 ? "changes" : "change"} in this policy`}</summary>${h.more.map(rule).join("")}</details>` : ""}
        <p class="res-history-note">${CHECKED[language]}</p>
      </section>`;
  }
  const CHECKED = {bn: "আমাদের সংগ্রহের নথি অনুযায়ী। প্রতিটি পরিবর্তন একজন মানুষ মিলিয়ে দেখেছেন।", en: "From the documents in our collection. Every change was checked by a person."};
  function renderChanges(policies) {  // page /changes: everything that was checked, policy by policy
    const bn = language === "bn";
    document.getElementById("results-container").innerHTML = `<div class="res-main"><h1 class="res-title">${bn ? "নীতিমালায় যা বদলেছে" : "What changed in the policies"}</h1>
      <p class="res-history-note">${policies.length ? CHECKED[language] : bn ? "এখনও কোনো পরিবর্তন মিলিয়ে দেখা হয়নি।" : "No change has been checked yet."}</p>${policies.map(p => `<section class="res-history">
        <h2>${escapeHTML(p.policy[language])}</h2><p class="res-history-note">${escapeHTML(p.editions.map(e => e[language]).join(" → "))}</p>
        ${p.rules.map(steps => ruleSteps(steps)).join("")}${p.rates ? rateSteps(p.rates) : ""}</section>`).join("")}</div>`;
  }
  function renderCard(evidence, index, data) {
    const isWeb = evidence.source_kind === "official_web";
    const source = safeURL(evidence.source_url);
    const snippet = snippetFor(evidence, wholeQuestion(data));
    const line = isWeb ? evidence.answer_line || "" : "";
    const viewer = withClause(sourceViewer(evidence), evidence, line || snippet);
    // The website of a stored clause also opens with the line marked and the panel on it (the server sends the reader
    // to the live page if the text is not there). For a web result `viewer` is that page already; this is the live one.
    const site = !source || /\.pdf(?:[?#]|$)/i.test(source) ? "" : !isWeb && /^https:\/\/[^/]+\.gov\.bd(?:\/|$)/i.test(source)
      ? withClause("/ui/page/" + encodeURIComponent(evidence.id) + "?q=" + encodeURIComponent(snippet.replace(/…$/, "").slice(0, 400)), evidence, snippet)
      : textFragmentURL(source, isWeb && line ? longestCell(line) : snippet, isWeb ? "" : evidence.text);
    const href = viewer || site || source;
    const ministry = ministryInfo(evidence);
    const host = hostOf(source);
    const agency = ministry ? ministry[language] : (host || (language === "bn" ? "সরকারি উৎস" : "Official source"));
    const meta = isWeb ? [agency, host && host !== agency ? host : "", language === "bn" ? "সরকারি ওয়েবসাইট" : "Government website"] :
      [agency, docType(evidence), evidence.page ? text("page") + " " + bnDigits(evidence.page) : ""];
    const icon = ministry ? `<img class="res-icon" src="${escapeHTML(ministry.logo)}" alt="">`
      : isWeb ? WEB_ICON : `<span class="res-icon res-icon-letter" aria-hidden="true">${escapeHTML((agency || "?").trim().charAt(0).toUpperCase())}</span>`;
    const title = escapeHTML(evidence.title || evidence.document_id || host || evidence.id);
    const updated = lastUpdated(evidence.text);
    const details = [
      evidence.published_at ? `<span>${escapeHTML(text("published"))}: ${escapeHTML(dateText(evidence.published_at))}</span>` : "",
      updated ? `<span>${language === "bn" ? "শেষ হালনাগাদ" : "Last updated"}: ${escapeHTML(updated)}</span>` : "",
      isWeb && evidence.checked_at ? `<span>${escapeHTML(text("checked"))}: ${escapeHTML(dateText(evidence.checked_at))}</span>` : "",
      source && viewer ? `<a href="${escapeHTML(source)}" target="_blank" rel="noopener noreferrer">${escapeHTML(text("source"))}</a>` : ""
    ].filter(Boolean).join("");
    const bn = language === "bn";
    return `<article id="clause-${index}" class="res-row">
      <div class="res-source">${icon}<span class="res-meta">${meta.filter(Boolean).map(escapeHTML).join(" · ")}</span></div>
      <h2 class="res-title">${href ? `<a href="${escapeHTML(href)}" target="_blank" rel="noopener noreferrer">${title}</a>` : title}</h2>
      ${cancelledNotice(evidence.cancelled, wholeQuestion(data))}${editionNote(evidence)}
      ${line ? webExcerpt(evidence.text, line) : `<p class="res-snippet"${endsInHeading(snippet) ? ` data-heading="${escapeHTML(evidence.id)}"` : ""}>${escapeHTML(snippet)}</p>`}
      <div class="res-actions">${viewer ? `<a class="res-btn res-btn-main" href="${escapeHTML(viewer)}" target="_blank" rel="noopener noreferrer">${isWeb ? (bn ? "ওয়েবসাইটে দেখুন" : "Open website") : (bn ? "পিডিএফে দেখুন" : "Open PDF")}</a>` : ""}${site ? `<a class="res-btn" href="${escapeHTML(site)}" target="_blank" rel="noopener noreferrer">${isWeb ? (bn ? "আসল ওয়েবসাইট" : "Live website") : (bn ? "ওয়েবসাইটে দেখুন" : "Open website")} ↗</a>` : ""}${!bn && /_C\d+$/.test(evidence.id || "") && /[\u0980-\u09ff]/.test(evidence.text) ? `<button type="button" class="res-btn" data-translate="${escapeHTML(evidence.id)}" data-quote="${escapeHTML((line || snippet).replace(/…$/, "").slice(0, 400))}">Translate to English</button>` : ""}</div>
      <p class="res-translation" aria-live="polite" hidden></p>
      ${historyBox(evidence.history, wholeQuestion(data))}
      <details class="res-more"><summary>${isWeb ? (bn ? "পুরো অংশ দেখুন" : "View full passage") : (bn ? "মূল ধারা দেখুন" : "View original clause")}</summary>
        <div class="res-full">${markLine(evidence.text, line || snippet)}</div>${details ? `<div class="res-facts">${details}</div>` : ""}</details>
    </article>`;
  }
  function renderConflictCard(conflict) {
    const valuesHTML = conflict.values.map(v => `
      <div class="conflict-value ${v.is_current ? 'is-current' : 'is-superseded'}">
        <div class="conflict-value-main">
          <span class="conflict-value-text">${escapeHTML(v.value)}</span>
          <span class="conflict-value-date">(${escapeHTML(v.date_display)})</span>
        </div>
        <div class="conflict-value-doc">${escapeHTML(v.display_name || v.doc_id)}</div>
        ${v.is_current
          ? '<div class="conflict-badge conflict-current">নতুন তারিখের উৎস</div>'
          : '<div class="conflict-badge conflict-superseded">আগের তারিখের উৎস</div>'}
      </div>
    `).join('');

    return `
      <div class="conflict-card">
        <div class="conflict-header">
          <span class="conflict-icon">⚠</span>
          <div>
            <div class="conflict-title">সময়ের সাথে পরিবর্তন সনাক্ত হয়েছে</div>
            <div class="conflict-subtitle">${escapeHTML(conflict.label)} - এই তথ্যের একাধিক মান পাওয়া গেছে</div>
          </div>
        </div>
        <div class="conflict-values">
          ${valuesHTML}
        </div>
        <div class="conflict-note">
          তারিখ অনুযায়ী উৎস সাজানো হয়েছে; কোনটি আইনগতভাবে প্রযোজ্য তা এখনও যাচাই করা হয়নি।
        </div>
      </div>`;
  }


  function renderOverview(data) {
    // Plain-language summaries for indexed clauses live in the PDF viewer panel.
    // Web research answers keep up to three source sentences with citations here.
    const overview = data.overview || {};
    const all = data.evidence || [];
    if (!all.some(e => e.source_kind === "official_web")) return "";
    const blocks = (overview.blocks || []).filter(b => !BOILERPLATE.test(b.text) && String(b.text).trim().length > 24).slice(0, 3);
    if (!blocks.length) return "";
    const citations = ids => ids.map(id => {
      const index = all.findIndex(e => e.id === id);
      if (index < 0) return "";
      const e = all[index];
      const url = withClause(sourceViewer(e), e, e.answer_line) || textFragmentURL(safeURL(e.source_url), snippetFor(e, wholeQuestion(data)), e.text);
      return `<a class="source-chip" href="${escapeHTML(url || "#clause-" + index)}" ${url ? 'target="_blank" rel="noopener noreferrer"' : ""}>${escapeHTML(bnDigits(index + 1))}</a>`;
    }).join(" ");
    return `<section class="answer-overview"><ol class="overview-points">${blocks.map(b => `<li><span>${escapeHTML(b.text)}</span> ${citations(b.evidence_ids || [])}</li>`).join("")}</ol></section>`;
  }
  function renderStage6Sources(data) {
    if (data.action === "REQUEST_WEB_PERMISSION") {
      // fast mode: ask, then re-run the same question with permission to read official websites
      const bn = language === "bn";
      const ask = (data.evidence || []).length
        ? (bn ? "নিচের ধারাগুলো প্রশ্নের সবচেয়ে কাছাকাছি, তবে এগুলোই উত্তর কি না নিশ্চিত হওয়া যায়নি। পড়ে মিলিয়ে নিন। সরকারি ওয়েবসাইটেও খুঁজব?"
              : "The clauses below are the closest ones, but it is not certain that they answer the question. Please read them. Search official government websites too?")
        : (bn ? "সংরক্ষিত নথিতে যথেষ্ট তথ্য পাওয়া যায়নি। সরকারি ওয়েবসাইটে খুঁজব?" : "Stored documents do not have enough information. Search official government websites?");
      return `<section class="res-status web-permission">
        <p class="res-status-q">${escapeHTML(ask)}</p>
        <div class="res-status-actions"><button type="button" class="btn-primary" data-web="yes">${bn ? "সরকারি উৎসে খুঁজুন" : "Search official sources"}</button><button type="button" class="btn-plain" data-web="no">${bn ? "এখন নয়" : "Not now"}</button></div>
        <p class="res-status-note">${escapeHTML(bn ? "শুধু .gov.bd সরকারি ওয়েবসাইট পড়া হবে।" : "Only official .gov.bd websites are read.")}</p></section>`;
    }
    if (data.action !== "REQUEST_RESEARCH_PERMISSION") return "";
    const offer = data.research_offer;
    const bn = language === "bn";
    if (!(offer && offer.available)) {
      return `<section class="res-status"><p>${escapeHTML(bn ? "সংরক্ষিত নথিতে যথেষ্ট তথ্য পাওয়া যায়নি, এবং এই বিষয়ের সরকারি ওয়েবসাইট চিহ্নিত করা যায়নি।" : "Not enough information in stored documents, and no official website could be identified for this topic.")}</p></section>`;
    }
    return `<section class="res-status research-controls" data-research-ticket="${escapeHTML(offer.ticket)}">
      <p class="res-status-q">${escapeHTML(bn ? "সংরক্ষিত নথিতে যথেষ্ট তথ্য পাওয়া যায়নি। সরকারি ওয়েবসাইটে খুঁজব?" : "Stored documents do not have enough information. Search official websites?")}</p>
      <div class="res-status-actions"><button type="button" class="btn-primary" data-research-action="approve">${bn ? "সরকারি উৎসে খুঁজুন" : "Search official sources"}</button><button type="button" class="btn-plain" data-research-action="deny">${bn ? "এখন নয়" : "Not now"}</button></div>
      <p class="res-status-note">${escapeHTML((bn ? "যেসব সাইটে খোঁজা হবে: " : "Sites searched: ") + (offer.hosts || []).join(", "))}. ${escapeHTML(bn ? "পাওয়া সরকারি তথ্য জ্ঞানভান্ডারে যোগ হবে।" : "Readable official content found will be added to the index.")}</p>
      <p class="research-state" role="status"></p></section>`;
  }
  const officialLinks = html => html.replace(/https:\/\/[a-z0-9.-]+\.gov\.bd(?:\/[^\s,<&]*)?/g,
    url => `<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`);
  async function translate(button) {
    // English machine translation of the shown line, made by the server's own model
    const box = button.closest(".res-row").querySelector(".res-translation");
    button.disabled = true; box.hidden = false; box.textContent = "Translating… (the first time can be slow)";
    try {
      const r = await fetch("/ui/clause/" + encodeURIComponent(button.dataset.translate) + "/translation?v=2&q=" + encodeURIComponent(button.dataset.quote), {credentials: "same-origin"});
      if (!r.ok) throw new Error("HTTP " + r.status);
      const t = await r.json();
      box.innerHTML = escapeHTML(t.translation);
      button.hidden = true;
    } catch (_) { box.textContent = "Translation is not available right now."; button.disabled = false; }
  }
  function renderSide(evidence) {
    // beside the results: the highlight colour and a short list of what was found
    const bn = language === "bn";
    const items = evidence.map((e, i) => `<li><a href="#clause-${i}"><span>${escapeHTML(e.title || e.document_id || hostOf(e.source_url))}</span><small>${escapeHTML(e.source_kind === "official_web" ? hostOf(e.source_url) : e.page ? text("page") + " " + bnDigits(e.page) : docType(e))}</small></a></li>`).join("");
    return `<aside class="res-side">${evidence.some(e => e.source_kind === "official_web" && e.answer_line) ? `<section><h2>${bn ? "হাইলাইটের রং" : "Highlight colour"}</h2><div class="hl-box"></div></section>` : ""}
      <section><h2>${bn ? "পাওয়া উৎস" : "Sources found"}</h2><ol>${items}</ol></section></aside>`;
  }
  async function findLinesEarly() {
    // While the reader looks at the results, the server finds the answer line in the first three PDFs, one after the other.
    // A scanned page needs some seconds for this; the highlight is then there when the PDF is opened.
    const links = [...document.querySelectorAll(".res-btn-main")].map(a => a.getAttribute("href")).filter(h => h.includes("/pdfjs/")).slice(0, 3);
    for (const href of links) {
      const file = new URL(href, location.origin).searchParams.get("file"), clause = href.match(/[#&]clause=([^&]+)/), quote = href.match(/&quote=([^&]+)/);
      if (!clause || !quote) continue;
      try { await fetch(`/ui/clause/${clause[1]}/locate?early=true&whole=true&q=${quote[1]}&f=${encodeURIComponent(file)}`, {credentials: "same-origin"}); } catch (_) { return; }
    }
  }
  function renderResults(data) {
    const route = data.route === "RAG" ? "rag" : data.route === "CLARIFY" ? "clarify" : "live";
    const found = data.status === "EVIDENCE_FOUND";
    let note = text(found ? "foundNote" : data.status === "UNAVAILABLE" ? "unavailableNote" : (data.evidence || []).length ? "closeNote" : "verifyNote");
    if (data.status === "CLARIFICATION_REQUIRED") note = data.answer;
    let html = found ? renderOverview(data)
      : (/^REQUEST_(RESEARCH|WEB)_PERMISSION$/.test(data.action || "") ? "" : `<section class="res-status res-note"><p>${escapeHTML(note)}</p></section>`);
    (data.conflicts || []).forEach(conflict => { html += renderConflictCard(conflict); });
    html += renderStage6Sources(data);
    if (!(data.evidence || []).length && data.answer && !/^REQUEST_/.test(data.action || "")) html += `<div class="no-results"><p>${officialLinks(escapeHTML(data.answer))}</p></div>`;
    (data.evidence || []).forEach((item, index) => { html += renderCard(item, index, data); });
    if ((data.evidence || []).length) html = `<div class="res-layout"><div class="res-main">${html}</div>${renderSide(data.evidence)}</div>`;
    if (debugMode()) html += `<details class="diagnostics"><summary>${escapeHTML(text("diagnostics"))}</summary>
      <p>Generation: ${escapeHTML(data.generation || "")} · Current applicability verified: ${Boolean(data.current_policy_verified)}</p>
      <p>${escapeHTML(text("backend"))}: ${escapeHTML(data.backend)}${String(data.backend).includes("corpus_bm25") ? `<br>${escapeHTML(text("baseline"))}` : ""}</p>
      <p>${escapeHTML(text("elapsed"))}: ${escapeHTML(data.elapsed_ms)} ms</p>
      <ul>${(data.warnings || []).map(w => `<li>${escapeHTML(w)}</li>`).join("")}</ul>
      <pre>${escapeHTML((data.trace || []).join(" → "))}</pre>
    </details>`;
    document.getElementById("results-container").innerHTML = html;
    document.querySelectorAll(".hl-box").forEach(box => window.unmochonColors && window.unmochonColors(box));
    document.querySelectorAll("[data-heading]").forEach(addNextLines);
    findLinesEarly();
    document.querySelectorAll("[data-translate]").forEach(b => b.addEventListener("click", () => translate(b)));
    document.querySelectorAll(".web-permission [data-web]").forEach(b => b.addEventListener("click", () => {
      if (b.dataset.web === "yes") runSearch(data.question, {allow_web: true});
      else b.closest(".web-permission").innerHTML = `<p>${escapeHTML(language === "bn" ? "ঠিক আছে, ওয়েবে খোঁজা হয়নি।" : "OK, the web was not searched.")}</p>`;
    }));
    const controls = document.querySelector(".research-controls");
    if (controls) {
      controls.querySelectorAll("[data-research-action]").forEach(button => {
        button.addEventListener("click", () => researchDecision(controls, button.dataset.researchAction));
      });
      if (researchJob && researchJob.ticket === controls.dataset.researchTicket) {
        controls.querySelectorAll("[data-research-action]").forEach(b => b.disabled = true);
        pollResearch(controls, researchJob.ticket);
      }
    }
  }
  async function researchPost(path, ticket, extra) {
    const res = await fetch(path, {method:"POST", credentials:"same-origin",
      headers:{"Content-Type":"application/json", "X-CSRF-Token":csrf()},
      body:JSON.stringify(Object.assign({ticket}, extra || {}))});
    if (!res.ok) throw new Error("Research action rejected (HTTP " + res.status + ")");
    return res.json();
  }
  async function researchDecision(controls, decision) {
    const ticket = controls.dataset.researchTicket;
    const status = controls.querySelector(".research-state");
    controls.querySelectorAll("button").forEach(b => b.disabled = true);
    try {
      const result = await researchPost("/ui/research/decision", ticket,
        {decision, allow_conditional_update:decision === "approve"});
      status.textContent = decision === "deny" ? (language === "bn" ? "ঠিক আছে, ওয়েবে খোঁজা হয়নি।" : "OK, the web was not searched.")
        : (language === "bn" ? "সরকারি উৎসে খোঁজা হচ্ছে…" : "Searching official sources…");
      if (result.status === "crawling") {
        researchJob = {ticket};
        pollResearch(controls, ticket);
      }
    } catch (err) { status.textContent = err.message; }
  }
  function cancelControl(controls, ticket) {
    if (controls.querySelector("[data-research-cancel]")) return;
    const button = document.createElement("button");
    button.type = "button"; button.dataset.researchCancel = "1";
    button.textContent = language === "bn" ? "বাতিল করুন" : "Cancel"; button.className = "btn-plain";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try { await researchPost("/ui/research/cancel", ticket); pollResearch(controls, ticket); }
      catch (err) { controls.querySelector(".research-state").textContent = err.message; }
    });
    controls.appendChild(button);
  }
  function pollResearch(controls, ticket) {
    if (researchPoll) clearTimeout(researchPoll);
    const progress = {crawling:"সরকারি উৎস অনুসন্ধান",staged_unverified:"Evidence সংগ্রহ হয়েছে",processing:"HTML/PDF/OCR processing",
      verifying:"উৎসের লেখা chunk করার প্রস্তুতি",updating:"নতুন তথ্য জ্ঞানভান্ডারে যোগ হচ্ছে",activating:"জ্ঞানভান্ডার সক্রিয় হচ্ছে",
      requerying:"মূল প্রশ্ন আবার অনুসন্ধান",answer_ready:"উত্তর প্রস্তুত",research_complete:"তথ্য যোগ ও অনুসন্ধান সম্পন্ন",no_usable_evidence:"পড়ার উপযোগী তথ্য পাওয়া যায়নি",
      failed:"গবেষণা থেকে উত্তর তৈরি হয়নি",crawl_failed:"সরকারি evidence সংগ্রহ হয়নি",cancelled:"গবেষণা বাতিল হয়েছে",cancelling:"গবেষণা বন্ধ হচ্ছে",
      expired:"অনুমতির মেয়াদ শেষ",recovery_required:"Index recovery diagnostic প্রয়োজন"};
    const update = async () => {
      if (!document.contains(controls)) return;
      const status = controls.querySelector(".research-state");
      try {
        const state = await researchPost("/ui/research/status", ticket);
        const detail = state.detail || {};
        const busy = ["crawling","processing","processed","verifying","updating","activating","requerying","staged_unverified"].includes(state.status);
        status.textContent = busy ? (language === "bn" ? "সরকারি উৎসে খোঁজা হচ্ছে… (" + (progress[state.status] || state.status) + ")" : "Searching official sources… (" + state.status + ")")
          : (progress[state.status] || state.status) + (detail.message_bn || detail.message ? " · " + (detail.message_bn || detail.message) : "");
        if (debugMode() && detail.issues) status.textContent += " · " + detail.issues.map(i => (i.reasons || []).join(", ")).join("; ");
        if (state.can_cancel) cancelControl(controls, ticket);
        if (["answer_ready","research_complete"].includes(state.status) && state.result) {
          researchJob = null; lastResult = state.result; renderResults(lastResult); return;
        }
        if (["crawling","processing","processed","verifying","updating","activating","requerying","cancelling","staged_unverified"].includes(state.status)) {
          researchPoll = setTimeout(update, 2000);
        } else {
          if (debugMode() && detail.error_type) status.textContent += " · " + detail.error_type + ": " + (detail.message || "");
          const cancel = controls.querySelector("[data-research-cancel]");
          if (cancel && !state.can_cancel) cancel.disabled = true;
        }
      } catch (err) { status.textContent = err.message; }
    };
    update();
  }
  function showLogin() {
    document.getElementById("login-panel").hidden = false;
  }
  function showError(message, question) {
    const container = document.getElementById("results-container");
    container.innerHTML = `<div class="error" role="alert"><p>${escapeHTML(message)}</p><button type="button" class="retry-button">${escapeHTML(text("retry"))}</button></div>`;
    container.querySelector("button").addEventListener("click", () => runSearch(question));
  }
  // Example questions of the home page (questions.json). What was asked is kept only in this tab and is gone when it is closed.
  let showExamples = () => {};
  function asked() { try { return JSON.parse(sessionStorage.getItem("unmochon-asked")) || []; } catch (_) { return []; } }
  function remember(data) {
    const top = (data.evidence || [])[0];
    if (!top) return;
    const topic = top.source_kind === "corpus_clause" ? top.ministry : "Websites";
    try { sessionStorage.setItem("unmochon-asked", JSON.stringify([{question: wholeQuestion(data), topic}, ...asked()].slice(0, 5))); } catch (_) { /* no storage: other examples each time */ }
  }
  const wordsOf = t => String(t).normalize("NFC").toLowerCase().split(/[\s,।?!.()\/-]+/).filter(Boolean);
  function suggest(all, typed) {
    // The questions whose words begin like the typed ones. The ending of a word may differ ("ভাতার", "ভাতা").
    const parts = wordsOf(typed);
    const fits = (words, t) => words.some(w => w.startsWith(t)) ? 1 : t.length > 4 && words.some(w => w.startsWith(t.slice(0, Math.max(4, t.length - 2)))) ? 0.6 : 0;
    const pool = all.map(x => ({x, words: [...wordsOf(x.bn), ...wordsOf(x.en)]}));
    const rare = parts.map(t => 1 / (1 + pool.filter(p => fits(p.words, t)).length));
    return pool.map(p => ({x: p.x, hits: parts.filter(t => fits(p.words, t)).length, s: parts.reduce((sum, t, n) => sum + fits(p.words, t) * rare[n], 0)}))
      .filter(f => f.hits && f.hits >= parts.length / 2).sort((a, b) => b.s - a.s).slice(0, 7).map(f => f.x);
  }
  function lessTyped(line, typed) {  // the letters that were typed stay thin, the rest is bold
    const at = line.toLowerCase().indexOf(typed.toLowerCase());
    if (at < 0) return `<b>${escapeHTML(line)}</b>`;
    const bold = t => t && `<b>${escapeHTML(t)}</b>`;
    return bold(line.slice(0, at)) + escapeHTML(line.slice(at, at + typed.length)) + bold(line.slice(at + typed.length));
  }
  const LENS = '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.8"/><path d="m13 13 4.5 4.5"/></svg>';
  function suggestWhileTyping(all) {
    const form = document.getElementById("search-form"), input = document.getElementById("question-input");
    const box = document.createElement("div"); box.className = "search-suggest"; box.id = "search-suggest"; box.setAttribute("role", "listbox");
    form.append(box);
    Object.entries({role: "combobox", "aria-autocomplete": "list", "aria-controls": box.id}).forEach(([k, v]) => input.setAttribute(k, v));
    let chosen = -1;
    const choose = n => {
      chosen = n;
      [...box.children].forEach((row, k) => row.setAttribute("aria-selected", String(k === n)));
      n < 0 ? input.removeAttribute("aria-activedescendant") : input.setAttribute("aria-activedescendant", box.children[n].id);
    };
    const show = open => { box.hidden = !open; form.classList.toggle("suggesting", open); input.setAttribute("aria-expanded", String(open)); if (!open) choose(-1); };
    const fill = () => {
      const typed = input.value.trim(), found = typed ? suggest(all, typed) : [];
      const shown = /[ঀ-৿]/.test(typed) ? "bn" : "en";  // the list is in the letters that are typed
      box.innerHTML = [{q: typed, line: typed}, ...found.map(x => ({q: x[shown], line: x[shown]}))].map((row, n) =>
        `<a role="option" tabindex="-1" id="suggest-${n}" aria-selected="false" lang="${shown}" href="/results?q=${encodeURIComponent(row.q)}">${LENS}<span>${lessTyped(row.line, typed)}</span></a>`).join("");
      show(found.length > 0);
    };
    input.addEventListener("input", fill);
    input.addEventListener("click", () => { if (box.hidden) fill(); });
    input.addEventListener("blur", () => show(false));
    form.addEventListener("submit", () => show(false));
    box.addEventListener("mousedown", event => event.preventDefault());  // the list stays until the click is done
    input.addEventListener("keydown", event => {
      if (box.hidden || event.isComposing) return;
      const rows = box.children.length;
      if (event.key === "Escape") show(false);
      else if (event.key === "ArrowDown") choose((chosen + 1) % rows);
      else if (event.key === "ArrowUp") choose((chosen <= 0 ? rows : chosen) - 1);
      else if (event.key === "Enter" && chosen >= 0) box.children[chosen].click();
      else return;
      event.preventDefault();
    });
    show(false);
  }
  let questions = Promise.resolve([]);  // questions.json; the search works without it
  // One of our questions in English: the box keeps it, and the stored documents are searched with the same question in Bangla.
  const inBangla = (all, question) => (all.find(x => x.en === question.trim()) || {bn: question.trim()}).bn;
  const VOICE = {
    bn: {button: "বাংলা বা ইংরেজিতে বলে প্রশ্ন করুন", listening: "শুনছি…", writing: "লেখা হচ্ছে…",
      ours: "কণ্ঠ আমাদের মডেলে যায়, রাখা হয় না।", browser: "ব্রাউজার আপনার কণ্ঠ তার নিজের সেবায়ও পাঠায় (Chrome হলে Google)।",
      "not-allowed": "মাইক্রোফোন বন্ধ আছে। ঠিকানার বারের বাঁ পাশের চিহ্নে ক্লিক করে মাইক্রোফোন চালু করুন।", "audio-capture": "কোনো মাইক্রোফোন পাওয়া যায়নি।",
      "no-speech": "কিছু শোনা যায়নি। আবার চেষ্টা করুন।", silent: "মাইক্রোফোন থেকে কোনো শব্দ আসছে না। Windows-এর Sound settings-এ সঠিক মাইক্রোফোনটি বাছাই করা আছে কি না দেখুন।",
      network: "কথা লেখায় বদলানো যাচ্ছে না। ইন্টারনেট দেখুন, অথবা Chrome ব্যবহার করুন।", other: "কণ্ঠ দিয়ে খোঁজা এখন কাজ করছে না। আবার চেষ্টা করুন, অথবা প্রশ্নটি লিখুন।"},
    en: {button: "Ask by voice, in Bangla or English", listening: "Listening…", writing: "Writing down…",
      ours: "Your voice goes to our model and is not kept.", browser: "The browser also sends your voice to its own service (Google in Chrome).",
      "not-allowed": "The microphone is blocked. Click the sign at the left of the address bar and allow it.", "audio-capture": "No microphone was found.",
      "no-speech": "Nothing was heard. Please try again.", silent: "No sound comes from the microphone. Check in the Sound settings of Windows that the right microphone is chosen.",
      network: "Your words could not be written down. Check the internet, or use Chrome.", other: "Voice search is not working right now. Please try again, or type the question."}
  };
  let nameVoiceButton = () => {}, nameTheme = () => {};
  // Did two services hear the same? Compared by pairs of letters, without spaces and signs.
  function alike(a, b) {
    const pairs = t => { const s = t.normalize("NFC").toLowerCase().replace(/[\s,।?!.'"‘’“”-]+/g, ""); return Array.from({length: Math.max(0, s.length - 1)}, (_, i) => s.slice(i, i + 2)); };
    const x = pairs(a), y = pairs(b), left = [...y], both = x.filter(p => { const i = left.indexOf(p); if (i >= 0) left.splice(i, 1); return i >= 0; }).length;
    return x.length + y.length ? 2 * both / (x.length + y.length) >= 0.85 : true;
  }
  // Records one question: until the speaker is silent, or stop() is called. Gives the sound for our own speech model;
  // {silent} tells whether the microphone gave no sound at all.
  async function record(show) {
    const stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    const context = new AudioContext(), meter = context.createAnalyser(), wave = new Float32Array(meter.fftSize);
    context.createMediaStreamSource(stream).connect(meter);
    const recorder = new MediaRecorder(stream), parts = [], start = Date.now();
    let quiet = 1, spoke = 0, last = 0, loudest = 0;
    recorder.ondataavailable = event => parts.push(event.data);
    const timer = setInterval(() => {
      meter.getFloatTimeDomainData(wave);
      const loud = Math.sqrt(wave.reduce((sum, x) => sum + x * x, 0) / wave.length), now = Date.now();
      loudest = Math.max(loudest, loud); show(loud);
      if (loud > 0) quiet = Math.min(quiet * 1.01, loud);  // the noise of the room
      if (loud > Math.max(0.003, 3 * quiet)) { spoke++; last = now; }  // also a soft voice or a weak microphone
      if (now - (last || start + 6000) > 2000 || now - start > 28000) stop();
    }, 100);
    const stop = () => { clearInterval(timer); if (recorder.state !== "inactive") recorder.stop(); };
    const sound = new Promise((done, failed) => {
      recorder.onstop = async () => {
        stream.getTracks().forEach(track => track.stop()); context.close(); show(0);
        if (spoke < 3) { done({audio: "", silent: loudest < 0.0005}); return; }
        try {
          const samples = (await new OfflineAudioContext(1, 1, 16000).decodeAudioData(await new Blob(parts).arrayBuffer())).getChannelData(0).slice(0, 480000);
          const peak = samples.reduce((most, x) => Math.max(most, Math.abs(x)), 0), louder = Math.min(20, 0.8 / (peak || 1));
          const bytes = new Uint8Array(Int16Array.from(samples, x => Math.max(-1, Math.min(1, x * louder)) * 32767).buffer);
          let text = "";
          for (let i = 0; i < bytes.length; i += 30000) text += String.fromCharCode(...bytes.subarray(i, i + 30000));
          done({audio: btoa(text)});
        } catch (error) { failed(error); }
      };
    });
    recorder.start();
    return {stop, sound};
  }
  function voiceSearch() {
    // The question is heard by our own speech models, which know Bangla and English, and at the same time by the browser. Ours is
    // searched; if the browser heard something else in Bangla, the results page offers that as "did you mean".
    // No button where the browser cannot listen.
    const Recognition = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
    if (!Recognition) return;
    let ours = false;
    fetch("/ui/voice").then(r => r.json()).then(state => { ours = state.ours && Boolean(navigator.mediaDevices); nameVoiceButton(); }).catch(() => {});
    const oneAtATime = /Android|iPhone|iPad/.test(navigator.userAgent || "");  // there two listeners cannot share the microphone
    const form = document.getElementById("search-form"), input = document.getElementById("question-input");
    const button = document.createElement("button"), message = document.createElement("div");
    button.type = "button"; button.className = "search-voice"; message.className = "voice-message"; message.hidden = true; message.setAttribute("role", "status");
    button.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/></svg>';
    form.insertBefore(button, form.querySelector('button[type="submit"]')); form.append(message);
    let now = null;  // the question being listened to
    const problem = line => { message.textContent = line; message.hidden = !line; };
    nameVoiceButton = () => {
      const words = VOICE[language];
      button.title = [words.button, ours && words.ours, !(ours && oneAtATime) && words.browser].filter(Boolean).join("\n"); button.setAttribute("aria-label", words.button);
    };
    // While listening the button moves and the empty box says so. Afterwards the box is as it was.
    const listening = (on, doing) => {
      button.classList.toggle("listening", on); button.setAttribute("aria-pressed", String(on));
      input.placeholder = doing || input.getAttribute("data-" + language + "-placeholder"); if (doing) button.setAttribute("aria-label", doing); else nameVoiceButton();
    };
    const search = (words, other) => {
      try { sessionStorage.setItem("unmochon-heard", JSON.stringify({words, other})); } catch (_) { /* no second reading */ }
      input.value = words; form.requestSubmit();  // the results page shows the words, so they can be corrected
    };
    const drop = () => { const old = now; now = null; if (old) { old.recording?.stop(); old.browser?.abort?.(); } listening(false); };
    // The browser's own service, in Bangla: what it wrote, or the problem. Without our models the words appear while they are spoken.
    function askBrowser(mine) {
      const hear = mine.browser = new Recognition(); let found = "", trouble = "";
      Object.assign(hear, {lang: "bn-BD", interimResults: true, continuous: Boolean(mine.recording)});
      return new Promise(done => {
        hear.onresult = event => {
          found = [...event.results].map(r => r[0].transcript).join("").trim();
          if (now === mine && !mine.recording) input.value = found;
        };
        hear.onerror = event => { trouble = event.error === "service-not-allowed" ? "not-allowed" : event.error; };
        hear.onend = () => done({found, trouble});
        try { hear.start(); } catch (_) { done({found, trouble: "other"}); }
      });
    }
    async function askOurs(audio) {
      const answer = await fetch("/ui/voice", {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf()}, body: JSON.stringify({audio})});
      if (!answer.ok) throw new Error(answer.status);
      return answer.json();
    }
    async function listen() {
      const words = VOICE[language], mine = now = {}, before = input.value, nothing = {text: "", language: ""};
      const within = (seconds, promise, or) => Promise.race([promise, new Promise(done => setTimeout(done, seconds * 1000, or))]);
      let written = nothing, trouble = "", heard = {found: "", trouble: ""};
      problem("");
      if (ours) try {
        mine.recording = await record(loud => button.style.setProperty("--loud", Math.min(1, loud * 9).toFixed(2)));
        if (now !== mine) { mine.recording.stop(); return; }
      } catch (error) { trouble = {NotAllowedError: "not-allowed", NotFoundError: "audio-capture"}[error.name] || "other"; }
      if (trouble === "not-allowed" || trouble === "audio-capture") { now = null; problem(words[trouble]); return; }
      const browser = mine.recording && oneAtATime ? null : askBrowser(mine);
      input.value = ""; listening(true, words.listening);
      if (mine.recording) {
        try {
          const {audio, silent} = await mine.recording.sound;
          mine.browser?.stop?.();
          if (now !== mine) return;
          listening(false, words.writing);
          const writing = audio ? askOurs(audio).catch(() => { ours = false; return nothing; }) : nothing;  // the next question is heard by the browser alone
          if (browser) heard = await within(4, browser, heard);
          written = await within(heard.found ? 15 : 60, writing, nothing);
          trouble = silent ? "silent" : "";
        } catch (_) { ours = false; trouble = "other"; }
      } else heard = await browser;
      if (now !== mine) return;  // stopped by the reader, who began to type
      now = null; listening(false);
      const mineHeard = written.text.length > 1 ? written.text : "";
      if (mineHeard || heard.found.length > 1) {
        // English is written in Bangla letters by the browser, so there its words are no second reading
        search(mineHeard || heard.found, mineHeard && written.language !== "en" && heard.found && !alike(mineHeard, heard.found) ? heard.found : ""); return;
      }
      input.value = before;
      if (heard.trouble !== "aborted") problem(words[trouble || heard.trouble || "no-speech"] || words.other);
    }
    button.addEventListener("click", () => {
      if (!now) return listen();
      if (now.recording) now.recording.stop(); else now.browser?.stop?.();  // a second click: that was the whole question
    });
    input.addEventListener("input", () => { if (now) drop(); problem(""); });
    input.addEventListener("click", () => { if (!now) problem(""); });
    nameVoiceButton();
  }
  function pickQuestions(all, before) {
    // The beginnings of the words are compared ("ভাতার" and "ভাতা"); a word that few of the questions have counts more.
    const starts = t => new Set(String(t).normalize("NFC").toLowerCase().split(/[\s,।?!.()-]+/).filter(w => w.length > 2).map(w => w.slice(0, 4)));
    const pool = all.filter(x => !x.list_only).map(x => ({...x, words: starts(x.bn + " " + x.en), luck: Math.random()}));
    const rare = w => 1 / pool.filter(x => x.words.has(w)).length;
    const alike = (x, text) => [...starts(text)].reduce((sum, w) => sum + (x.words.has(w) ? rare(w) : 0), 0);
    const best = score => pool.map(x => ({x, s: score(x)})).sort((a, b) => b.s - a.s).slice(0, 3);
    if (before.length) {  // the last question counts most; the same subject, then the same words
      const old = before.map(b => b.question);
      return best(x => old.some(q => q.includes(x.bn)) ? -1 : 0.3 * x.luck + before.reduce((sum, b, i) =>
        sum + (alike(x, b.question) + (b.topic === x.topic ? 1 : 0)) * 0.25 ** i, 0)).map(f => f.x);
    }
    const mixed = pool.sort((a, b) => a.luck - b.luck), topics = [...new Set(mixed.map(x => x.topic))].slice(0, 3);
    return topics.map(t => mixed.find(x => x.topic === t));
  }
  // "Did you mean": the question with misspelled words put right, and what the browser heard if it was spoken. The search does not wait for it.
  let meant = [];
  function showMeant() {
    const results = document.getElementById("results-container"); if (!results) return;
    document.querySelector(".meant")?.remove();
    if (!meant.length) return;
    const before = new Set((new URLSearchParams(location.search).get("q") || "").split(/\s+/));
    const line = document.createElement("p"); line.className = "meant"; line.append(language === "bn" ? "আপনি কি বলতে চেয়েছেন: " : "Did you mean: ");
    meant.forEach(question => {
      const link = document.createElement("a"); link.href = "/results?q=" + encodeURIComponent(question);
      question.split(/(\s+)/).forEach(word => {  // the words that differ stand out
        const b = document.createElement(before.has(word) || !word.trim() ? "span" : "b"); b.textContent = word; link.append(b);
      });
      line.append(link);
    });
    results.before(line);
  }
  async function askMeant(question) {
    let spoken = {};
    try { spoken = JSON.parse(sessionStorage.getItem("unmochon-heard")) || {}; } catch (_) { /* typed */ }
    meant = spoken.words === question && spoken.other ? [spoken.other] : []; showMeant();
    const answer = await fetch("/ui/meant?q=" + encodeURIComponent(question), {credentials: "same-origin"}).then(r => r.ok ? r.json() : {}).catch(() => ({}));
    if (answer.question && !meant.includes(answer.question)) { meant = [answer.question, ...meant]; showMeant(); }
  }
  async function runSearch(question, opts) {
    const loading = document.getElementById("loading");
    if (!loading) return;
    if (question.trim().length < 2 || question.length > 2000) { showError(text("invalid"), question); return; }
    if (!csrf()) { showLogin(); showError(text("signIn"), question); return; }
    if (activeController) activeController.abort();
    const controller = new AbortController(); activeController = controller;
    loading.textContent = opts && opts.allow_web ? (language === "bn" ? "সরকারি ওয়েবসাইটে খোঁজা হচ্ছে…" : "Searching official websites…") : text("loading");
    loading.hidden = false;
    document.getElementById("results-container").innerHTML = "";
    const timeout = setTimeout(() => controller.abort(), 600000); // a CPU laptop can need minutes
    try {
      const response = await fetch("/ui/query", {
        method: "POST", credentials: "same-origin", signal: controller.signal,
        headers: {"Content-Type":"application/json", "X-CSRF-Token":csrf()},
        body: JSON.stringify(Object.assign({question: inBangla(await questions, question), top_k:5}, opts || {}))
      });
      if (response.status === 401) { showLogin(); throw new Error(text("expired")); }
      if (response.status === 503) throw new Error(text("rate"));
      if (response.status === 502) throw new Error(text("models"));
      if (!response.ok) throw new Error(text("error"));
      lastResult = await response.json(); remember(lastResult); renderResults(lastResult);
    } catch (error) {
      if (activeController === controller) showError(error.name === "AbortError" ? text("slow") : error.message, question);
    } finally {
      clearTimeout(timeout);
      if (activeController === controller) { loading.hidden = true; activeController = null; }
    }
  }
  function offerApp(button) {  // landing page: the browser offers to install the app
    window.addEventListener("beforeinstallprompt", event => {
      event.preventDefault(); button.hidden = false;
      button.onclick = () => { button.hidden = true; event.prompt(); };
    });
  }
  function applyLanguage() {
    document.documentElement.lang = language;
    document.querySelectorAll("[data-bn][data-en]").forEach(el => { el.textContent = el.getAttribute("data-" + language); });
    document.querySelectorAll("a[data-question]").forEach(a => { a.href = "/results?q=" + encodeURIComponent(a.dataset[language]); });  // landing page
    const input = document.getElementById("question-input");
    input.placeholder = input.getAttribute("data-" + language + "-placeholder") || text("invalid");
    input.setAttribute("aria-label", language === "bn" ? "আপনার প্রশ্ন" : "Your question");
    document.getElementById("lang-toggle-link").textContent = language === "bn" ? "English" : "বাংলা";
    const now = document.querySelector(".lang-now"); if (now) now.textContent = language === "bn" ? "বাংলা" : "English";
    // Whole interface follows the language; the emblem stays, the wordmark is Bangla or English.
    const word = document.querySelector(".word-main");
    if (word) { word.src = (unmochonTheme.isDark() ? "/static/landing/word_" : "/logo/unmochon_word_") + language + ".png"; word.alt = language === "bn" ? "উন্মোচন" : "Unmochon"; }
    document.title = document.querySelector(".results-page")
      ? (language === "bn" ? "উন্মোচন | ফলাফল" : "Unmochon | Results")
      : (language === "bn" ? "উন্মোচন" : "Unmochon");
    const submit = document.querySelector('#search-form button[type="submit"]');
    if (submit) submit.setAttribute("aria-label", language === "bn" ? "খুঁজুন" : "Search");
    const home = document.querySelector(".search-logo");
    if (home) home.setAttribute("aria-label", language === "bn" ? "হোম" : "Home");
    if (lastResult) (lastResult.evidence ? renderResults : renderChanges)(lastResult);
    showExamples();
    showMeant();
    nameVoiceButton();
    nameTheme();
  }
  document.addEventListener("DOMContentLoaded", () => {
    questions = fetch("/static/questions.json").then(r => r.json()).catch(() => []);
    // Results page: labelled language switch at the top right. Home page: the language line sits under the search box.
    const bar = document.querySelector(".results-page .top-bar"), languageLine = document.querySelector(".lang-toggle");
    if (bar) {
      const box = document.createElement("div"); box.className = "lang-switch";
      box.innerHTML = '<span class="lang-label">ভাষা / Language</span><span class="lang-now" aria-current="true"></span>';
      box.appendChild(document.getElementById("lang-toggle-link"));
      languageLine.hidden = true; bar.appendChild(box);
    }
    voiceSearch();
    const box = document.createElement("div");
    box.className = "home-examples";  // home page: three questions, chosen by what was asked before
    questions.then(all => {
      suggestWhileTyping(all);
      const three = pickQuestions(all, asked());
      showExamples = () => box.replaceChildren(...three.map(x => {
        const a = document.createElement("a"); a.href = "/results?q=" + encodeURIComponent(x[language]); a.textContent = x[language]; return a;
      }));
      showExamples();
    });
    if (document.querySelector(".home-page")) {
      const about = document.createElement("a"); about.href = "/"; about.className = "home-about";
      about.dataset.bn = "উন্মোচন কীভাবে কাজ করে"; about.dataset.en = "How Unmochon works";
      document.querySelector(".search-area").append(box, about, languageLine);
    }
    const logo = document.querySelector(".search-logo"); if (logo) logo.href = "/search";
    const install = document.getElementById("install-app"); if (install) offerApp(install);
    const theme = document.createElement("button"); theme.type = "button"; theme.className = "theme-switch";
    const showTheme = () => {
      const dark = unmochonTheme.isDark();
      theme.title = language === "bn" ? (dark ? "হালকা মোড" : "গাঢ় মোড") : (dark ? "Light mode" : "Dark mode"); theme.setAttribute("aria-label", theme.title);
      theme.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${dark
        ? '<circle cx="12" cy="12" r="4.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>'
        : '<path d="M20 14.2A8.2 8.2 0 0 1 9.8 4a8.2 8.2 0 1 0 10.2 10.2z"/>'}</svg>`;
    };
    theme.addEventListener("click", unmochonTheme.toggle); addEventListener("unmochon-theme", applyLanguage); nameTheme = showTheme;
    (document.querySelector(".lang-switch") || languageLine).append(theme);
    navigator.serviceWorker?.register("/sw.js").catch(() => { /* the website works without the app */ });
    const colors = document.createElement("script"); colors.src = "/pdfjs/web/unmochon_colors.js"; document.head.appendChild(colors);
    try { language = localStorage.getItem("unmochon-language") === "en" ? "en" : "bn"; } catch (_) {}
    applyLanguage();
    document.getElementById("lang-toggle-link").addEventListener("click", event => {
      event.preventDefault(); language = language === "bn" ? "en" : "bn";
      try { localStorage.setItem("unmochon-language", language); } catch (_) {}
      applyLanguage();
    });
    document.getElementById("search-form").addEventListener("submit", event => {
      const q = document.getElementById("question-input").value.trim();
      if (q.length < 2 || q.length > 2000) { event.preventDefault(); document.getElementById("question-input").setCustomValidity(text("invalid")); document.getElementById("question-input").reportValidity(); }
    });
    document.getElementById("question-input").addEventListener("input", event => { event.target.setCustomValidity(""); });
    const signIn = async key => {
      const input = document.getElementById("access-key");
      try {
        const response = await fetch("/ui/login", {method:"POST", credentials:"same-origin", headers:{"Content-Type":"application/json"}, body:JSON.stringify({key})});
        input.value = "";
        if (!response.ok) throw new Error(text("wrongKey"));
        const result = await response.json(); document.querySelector('meta[name="ui-csrf"]').content = result.csrf;
        document.getElementById("login-panel").hidden = true;
        document.getElementById("login-error").textContent = "";
        const q = new URLSearchParams(location.search).get("q"); if (q) { askMeant(q); runSearch(q); }
      } catch (error) { input.value = ""; document.getElementById("login-error").textContent = error.message; }
    };
    document.getElementById("login-form").addEventListener("submit", event => { event.preventDefault(); signIn(document.getElementById("access-key").value); });
    const scanned = /^#key=([\w-]+)$/.exec(location.hash);  // from the QR code; the key does not stay in the address
    if (scanned) history.replaceState(null, "", location.pathname + location.search);
    if (!csrf()) { showLogin(); if (scanned) signIn(scanned[1]); }
    const q = new URLSearchParams(location.search).get("q");
    if (location.pathname === "/changes") {
      fetch("/ui/changes", {credentials: "same-origin"}).then(r => r.ok ? r.json() : Promise.reject(new Error(text("expired"))))
        .then(found => { lastResult = found; renderChanges(found); }).catch(error => showError(error.message, ""));
    } else if (q && document.getElementById("results-container")) {
      document.getElementById("question-input").value = q;
      askMeant(q); runSearch(q);
    }
  });
}());
