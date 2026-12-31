// Wiring regression checks using the shipped renderer, with a minimal DOM test harness.
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const path = require('path');
const filename = path.join(__dirname, '../src/unmochon_live/ui/static/app.js');
let source = fs.readFileSync(filename, 'utf8');
source = source.replace(/\}\(\)\);\s*$/, 'globalThis.testRenderer = {renderCard, renderResults, renderChanges, viewerURL, pickQuestions, suggest, lessTyped, voiceSearch, inBangla, alike}; }());');
const output = {innerHTML: ''};
const context = {setTimeout, fetch: async () => ({json: async () => ({ours: false})}), navigator: {}, URL, URLSearchParams, location: {origin: 'http://localhost:8000', search: ''},
  document: {addEventListener() {}, getElementById() {return output;}, querySelector() {return null;}, querySelectorAll() {return [];}}};
vm.createContext(context); vm.runInContext(source, context);
const renderer = context.testRenderer;
const result = {question: 'query', route: 'RAG', status: 'EVIDENCE_FOUND', backend: 'original_hybrid_two_stage',
  elapsed_ms: 1, evidence: [{id: 'c', text: '<script>bad()</script> exact clause', page: 7,
  title: '<img src=x onerror=bad()>', source_kind: 'corpus_clause', confidence_tier: 'high',
  extracted: [{label: 'বয়স', value: '৬৫'}], explanation: 'Original explanation <b>escaped</b>',
  source_url: 'https://example.gov.bd/source', viewer_url: '/pdfjs/web/viewer.html?file=/pdf/policy.pdf#page=7&search=exact&highlight=true'}]};
renderer.renderResults(result);
// Compact rows: explanations and extracted-value boxes live in the PDF viewer panel, not here.
assert(!output.innerHTML.includes('class="extracted-values"'));
assert(!output.innerHTML.includes('class="explanation-box"'));
assert(output.innerHTML.includes('class="res-row"'));
assert(output.innerHTML.includes('/pdfjs/web/viewer.html'));
assert(output.innerHTML.includes('&amp;clause=c'), 'viewer link carries the clause id for the tooltip');
assert(output.innerHTML.includes('পৃষ্ঠা ৭'));
assert(!output.innerHTML.includes('class="diagnostics"'), 'diagnostics only with ?debug=1');
assert(output.innerHTML.includes('https://example.gov.bd/source'));
assert(output.innerHTML.includes('&lt;script&gt;bad()&lt;/script&gt;'));
assert(!output.innerHTML.includes('<script>'));
assert(!output.innerHTML.includes('<img src=x'));
result.evidence[0].source_url = 'javascript:alert(1)';
result.evidence[0].viewer_url = 'https://evil.example/pdfjs/web/viewer.html';
renderer.renderResults(result);
assert(!output.innerHTML.includes('javascript:'));
assert(!output.innerHTML.includes('evil.example'));
// Web result: title links to the page with a text fragment that highlights the quoted sentence.
renderer.renderResults({question: 'ভোটার নিবন্ধন', status: 'EVIDENCE_FOUND', route: 'LIVE', evidence: [{id: 'w', source_kind: 'official_web',
  title: 'NID', source_url: 'https://ec.gov.bd/page', text: 'কনটেন্টটি শেষ হাল-নাগাদ করা হয়েছে: ২ মার্চ ২০২৬\nনতুন ভোটার নিবন্ধন এর জন্য ফরম ০২ নির্ভুলভাবে পূরণ করতে হবে।'}]});
assert(output.innerHTML.includes('https://ec.gov.bd/page#:~:text='));
assert(output.innerHTML.includes('শেষ হালনাগাদ'), 'last-updated moved into source details');
assert(!/res-snippet">[^<]*হাল-নাগাদ/.test(output.innerHTML), 'boilerplate kept out of the snippet');
result.conflicts = [{label:'বয়স', values:[{value:'৬৫', date_display:'2025', display_name:'New',is_current:true},{value:'৬০',date_display:'2013',display_name:'Old',is_current:false}]}];
renderer.renderResults(result);
assert(output.innerHTML.includes('class="conflict-card"'));
assert(output.innerHTML.includes('is-current'));
assert(output.innerHTML.includes('is-superseded'));
console.log('Renderer checks passed: compact rows, PDF links with clause id, web text-fragment links, conflicts, escaping, unsafe URL rejection.');
// A cancelled document carries a warning with the exact line and a link to it.
renderer.renderResults({question: 'q', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'Old_C1', source_kind: 'corpus_clause', text: 'বয়স ১৮ বছর হতে হবে।',
  cancelled: {new_doc: 'New', new_title: '<b>New</b>', new_clause: 'New_C7', line: 'নীতিমালা/২০১৩ বাতিল বলে গণ্য হবে।', viewer_url: null}}]});
assert(output.innerHTML.includes('class="res-cancelled"') && output.innerHTML.includes('নীতিমালা/২০১৩ বাতিল বলে গণ্য হবে।'));
assert(output.innerHTML.includes('/static/clause.html#clause=New_C7&amp;quote=') && !output.innerHTML.includes('<b>New'));
console.log('Cancelled-document warning passed.');

const warned = {new_doc: 'New', new_title: 'N', new_clause: 'New_C7', line: 'বাতিল বলে গণ্য হবে।', now: {id: 'New_C9', page: 5, text: 'নতুন নিয়মে বয়স ১৮ বছরের ঊর্ধ্বে।'}};
renderer.renderResults({question: 'বয়স', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [warned, {...warned, now: null, again: true}].map(
  (cancelled, i) => ({id: 'Old_C' + i, source_kind: 'corpus_clause', text: 'বয়স ১৮ বছর হতে হবে।', cancelled}))});
assert(output.innerHTML.includes('নতুন নিয়মে বয়স ১৮ বছরের ঊর্ধ্বে।') && output.innerHTML.includes('clause=New_C9'));
assert.equal(output.innerHTML.split('বাতিল বলে গণ্য হবে।</blockquote>').length, 2);
console.log('Newer rule in the warning passed.');
renderer.renderResults({question: 'বয়স', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'D_C1', source_kind: 'corpus_clause', text: 'বয়স ১৮ বছর হতে হবে।', source_url: 'https://dss.gov.bd/p'},
  {id: 'WEB_ab_C0001', source_kind: 'official_web', text: 'ফি ২০ টাকা দিতে হবে।', answer_line: 'ফি ২০ টাকা দিতে হবে।', source_url: 'https://land.gov.bd/f'}]});
assert(output.innerHTML.includes('/ui/page/D_C1?q=') && output.innerHTML.includes('/ui/page/WEB_ab_C0001#clause='));
assert(output.innerHTML.includes('https://land.gov.bd/f#:~:text='));
console.log('Website links passed.');
// Rule history: the editions side by side, folded changes, the yearly amounts and the /changes page.
const step = (year, value, latest) => ({when: {bn: year, en: year}, latest, then: !latest, values: [[value, 'টাকা']], line: `আয় <i>${value}</i> টাকা`, id: `P_${year}_C1`, page: 3, viewer_url: null});
const steps = [step('২০১৩', 12000, false), step('২০২৪', 150000, true)], rates = {steps: [[2013, 300], [2016, 500]], id: 'P_C4', page: 4, viewer_url: null};
const box = {when: {bn: '২০১৩', en: '2013'}, newer: {bn: '২০২৪', en: '2024'}, policy: {bn: 'ভাতা', en: 'Allowance'}, same_rule: true, asked: 2015, shown: [steps], more: [steps], rates, others: []};
renderer.renderResults({question: 'আয়', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'P_C1', source_kind: 'corpus_clause', text: 'আয় ১২,০০০ টাকা', history: box}]});
for (const part of ['নতুন সংস্করণ আছে: ২০২৪', '১২,০০০ টাকা', '১,৫০,০০০ টাকা', '২০১৫ সালে এটি ছিল', 'is-latest', 'আরও ১টি পরিবর্তন', '<b>৫০০ টাকা</b>', 'clause=P_%E0%A7%A8%E0%A7%A6%E0%A7%A7%E0%A7%A9_C1'])
  assert(output.innerHTML.includes(part), part);
assert(!output.innerHTML.includes('<i>'));
renderer.renderChanges([{policy: box.policy, editions: [box.when, box.newer], rules: [steps], rates: null}]);
assert(output.innerHTML.includes('২০১৩ → ২০২৪') && output.innerHTML.includes('১,৫০,০০০ টাকা'));
console.log('Rule history passed.');
// An English question marks the line that answers it, found with the Bangla question of the server (য় typed as one character, stored as two).
renderer.renderResults({question: 'income limit', translated: 'বার্ষিক আ\u09DF', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'D_C1', source_kind: 'corpus_clause',
  text: '(ক) স্থায়ী বাসিন্দা হতে হবে;\n(খ) প্রার্থীর গড় আ\u09AF\u09BC ১৫,০০০ টাকা;', viewer_url: '/pdfjs/web/viewer.html?file=/pdf/p.pdf'}]});
assert(decodeURIComponent(output.innerHTML.match(/quote=([^"&]*)/)[1]).includes('১৫,০০০'));
console.log('English question marks the right line.');
// The line chosen by the reranker wins over counting words, and the colour box stays a thing of website results.
renderer.renderResults({question: 'আয় বাসিন্দা স্থায়ী', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'D_C1', source_kind: 'corpus_clause', answer_line: '(খ) প্রার্থীর গড় আয় ১৫,০০০ টাকা;',
  text: '(ক) স্থায়ী বাসিন্দা হতে হবে;\n(খ) প্রার্থীর গড় আয় ১৫,০০০ টাকা;', viewer_url: '/pdfjs/web/viewer.html?file=/pdf/p.pdf'}]});
assert(decodeURIComponent(output.innerHTML.match(/quote=([^"&]*)/)[1]).startsWith('(খ)') && !output.innerHTML.includes('hl-box'));
console.log('Line of the reranker passed.');
// The line for the PDF is cut out of the clause as it stands, with the short sentence in between.
const short = 'বিজ্ঞপ্তি ব্যতীত কোনো আবেদন গ্রহণ করা যাবে না। গ্রহণ। এবং আবেদন ফি বাবদ প্রাপ্ত অর্থ কোষাগারে জমা হবে।';
renderer.renderResults({question: 'আবেদন ফি কোষাগারে', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'P_C1', source_kind: 'corpus_clause', text: short,
  answer_line: 'এবং আবেদন ফি বাবদ প্রাপ্ত অর্থ কোষাগারে জমা হবে।', viewer_url: '/pdfjs/web/viewer.html?file=/pdf/p.pdf#page=1'}]});
assert(output.innerHTML.includes('quote=' + encodeURIComponent(short)));
console.log('Line for the PDF passed.');
const item = 'ব্যয় বার্ষিক বাজেট বরাদ্দ থেকে নির্বাহ করা যাবে। ৩। ডিলারশিপের জন্য আবেদনকারীর যোগ্যতা ৩.১ আবেদনকারীকে ইউনিয়নের বাসিন্দা হতে হবে;';
renderer.renderResults({question: 'যোগ্যতা', status: 'EVIDENCE_FOUND', route: 'RAG', evidence: [{id: 'P_C1', source_kind: 'corpus_clause', text: item,
  answer_line: item.slice(item.indexOf('ডিলারশিপের')), viewer_url: '/pdfjs/web/viewer.html?file=/pdf/p.pdf#page=1'}]});
assert(output.innerHTML.includes('quote=' + encodeURIComponent(item.slice(item.indexOf('৩।')))));
console.log('Line starts at its number passed.');
// Example questions of the home page follow the subject of the last question, or what is being typed.
const all = JSON.parse(fs.readFileSync(path.join(__dirname, '../src/unmochon_live/ui/static/questions.json'), 'utf8'));
for (let n = 0; n < 50; n++) {
  const fresh = renderer.pickQuestions(all, []);
  assert(fresh.length === 3 && new Set(fresh.map(x => x.topic)).size === 3);
  const asked = [{question: 'প্রতিবন্ধী ভাতা কত টাকা?', topic: 'Social Welfare'}, {question: 'সার ডিলার', topic: 'Agriculture'}];
  const next = renderer.pickQuestions(all, asked);
  assert(next.every(x => x.topic === 'Social Welfare') && next.some(x => x.bn.includes('প্রতিবন্ধী ভাতা')));
  assert(!renderer.pickQuestions(all, [{question: all[0].bn, topic: all[0].topic}]).some(x => x.bn === all[0].bn));
}
for (const typed of ['pass', 'পাস', 'পাসপোর্ট', 'Passport'])
  assert(renderer.suggest(all, typed).length && renderer.suggest(all, typed).every(x => x.en.includes('passport')), typed);
assert(renderer.suggest(all, 'প্রতিবন্ধী ভাতার').every(x => x.bn.includes('প্রতিবন্ধী')));
assert(renderer.suggest(all, 'zzzz').length === 0 && renderer.suggest(all, 'a').length === 7);
assert(renderer.inBangla(all, all[0].en) === all[0].bn && renderer.inBangla(all, ' my own question ') === 'my own question');
assert(renderer.lessTyped('How do I renew a passport?', 'pass') === '<b>How do I renew a </b>pass<b>port?</b>');
assert(!renderer.lessTyped('<img src=x>', 'img').includes('<img'));
console.log('Example questions passed.');
// Asking by voice: the words are searched when the browser has heard them; a problem is told and the box stays as it was.
const part = () => ({on: {}, getAttribute: () => 'লিখুন', classList: {toggle() {}}, setAttribute() {}, append() {}, addEventListener(name, f) { this.on[name] = f; }});
const form = {...part(), sent: 0, append(x) { this.message = x; }, querySelector() {}, insertBefore(x) { this.button = x; }, requestSubmit() { this.sent++; }};
const input = {...part(), value: 'old'};
Object.assign(context.document, {createElement: part, getElementById: id => id === 'search-form' ? form : input});
renderer.voiceSearch();
assert(!form.button, 'no button where the browser cannot listen');
let mic;
context.SpeechRecognition = class { start() { mic = this; } };
const later = () => new Promise(done => setImmediate(done));
(async () => {
  renderer.voiceSearch(); form.button.on.click();
  assert(mic.lang === 'bn-BD' && form.message.hidden && input.placeholder === 'শুনছি…' && input.value === '');
  mic.onerror({error: 'not-allowed'}); mic.onend(); await later();
  assert(form.sent === 0 && input.value === 'old' && input.placeholder === 'লিখুন' && !form.message.hidden && form.message.textContent.includes('মাইক্রোফোন'));
  form.button.on.click(); mic.onresult({results: [[{transcript: 'বয়স্ক ভাতা '}], [{transcript: 'কত টাকা'}]]}); mic.onend(); await later();
  assert(form.sent === 1 && input.value === 'বয়স্ক ভাতা কত টাকা' && form.message.hidden);
  assert(renderer.alike('বয়স্ক ভাতা কত টাকা?', 'বয়স্ক ভাতা কত টাকা') && !renderer.alike('আমি পাসপোর্ট করব', 'army passport to make'));
  console.log('Asking by voice passed.');
})().catch(error => { console.error(error); process.exit(1); });
