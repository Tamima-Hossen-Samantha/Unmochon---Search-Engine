# Unmochon: project status (handoff for the next session)

Bangla/English/Banglish clause-level search over Bangladesh government policy PDFs
(Social Welfare, Agriculture, Disaster Management). ULAB CSE capstone.

## How it works (as built)
- Offline: 523 PDFs → OCR (digital text ≥0.6, else Tesseract ≥0.5, else ApsisOCR, 300 DPI, word boxes)
  → layout filter (LiLT for SW, rules for AG/DM) → clause split → 14,906 clauses
  (SW 3,309 · AG 7,439 · DM 4,158) → BM25 pickle + BAAI/bge-m3 vectors in ChromaDB.
- Online (`UI/app.py`): translate to Bangla (English: NLLB-200 + dictionary; Banglish: Ollama qwen2.5)
  → BM25 + BGE-M3 → RRF (k=60) → union pool (top 30 hybrid + top 30 dense) → BAAI/bge-reranker-v2-m3
  with document title → confidence gate 0.7676 (chosen on dev by balanced accuracy; below it the clause
  is still shown with a "not verified" warning) → rule extractors → conflict check (confidence ≥0.85)
  → PDF.js highlight + explanation (local Ollama, made when a clause is opened; template if it is off) + browser voice. Settings: `config/reranker.json`
  (`{"model": "BAAI/bge-reranker-v2-m3", "pool": "union", "title": true, "numbers": false, "threshold": 0.7676, "enabled": true}`).
- PT-NLI contradiction detection (offline, not wired into search): see `docs/REVIEW_BRIEF.md`.
  210,879 candidate pairs → 6,562 after prefilter; S (mDeBERTa NLI) not human-labelled;
  T unknown for all pairs (no dates); U detector passes 16/16 fixtures but not run on all pairs.
  No verified contradictions yet.
- GovKG (`data/govkg/govkg.json`): 15,579 nodes, 15,228 edges, 0 contradiction edges. The app does not read it. Its temporal part is
  `data/govkg/rule_history.json` (policy, rule, number, date), which the app does read; see "Rule history" below.

## Evaluation (all measured, `benchmarks/dataset300/`)
300 LLM-drafted questions, dev / held-out split by document family. 53 held-out answerable questions
(SW 13, AG 20, DM 20):

| Method | Hit@1 | Hit@5 | MRR@5 | nDCG@10 | PDF@1 | Time | p (Hit@1 vs Unmochon) |
|---|---|---|---|---|---|---|---|
| BM25 | 32.1% | 50.9% | 0.393 | 0.466 | 43.4% | 0.04 s | <0.0001 |
| LaBSE | 7.5% | 15.1% | 0.101 | 0.145 | 13.2% | 0.06 s (CPU) | <0.0001 |
| mE5-large | 34.0% | 69.8% | 0.450 | 0.546 | 56.6% | 0.30 s (CPU) | <0.0001 |
| BGE-M3 | 43.4% | 71.7% | 0.540 | 0.629 | 67.9% | 0.02 s | 0.0075 |
| Hybrid RRF | 41.5% | 69.8% | 0.542 | 0.623 | 60.4% | 0.07 s | 0.0023 |
| Hybrid + reranker | 58.5% | 83.0% | 0.691 | 0.744 | 77.4% | 0.57 s | 0.2891 (not significant) |
| Unmochon | 66.0% | 84.9% | 0.739 | 0.779 | 79.2% | 0.72 s | - |

p = exact McNemar. Hit@5 vs BGE-M3: p=0.065 (not significant). Times without "(CPU)" are from the uni GPU;
do not compare them with the CPU ones. App response time on the laptop CPU: not measured.

Allowed headline: Unmochon significantly beats every embedding model tested (including mE5-large) on Hit@1;
its lead over a plain reranker is not significant.

Out of scope (held-out): unrelated 15/15 flagged, on-topic but not in our PDFs 7/10, answerable answered
confidently 51/53, first clause correct in 34 of those 51.

Typos (Hit@5, correct -> typo, 41 pairs): Unmochon 90.2->61.0, Hybrid+reranker 87.8->53.7, BGE-M3 70.7->46.3,
mE5 75.6->41.5, Hybrid 75.6->34.1, BM25 65.9->22.0, LaBSE 14.6->7.3.

Web search (`results/web_eval/`, 30 questions): an official passage came back for 13/30, all sites were
unreachable for 10/30, and the filled sheet marks 1/30 as answering the question.

That run used the agent before these fixes: table rows kept, pages read in parallel, links followed by question words,
passages accepted only above the reranker threshold (chosen on dev policy questions, not on web questions), saved copies
when a site is down, Home and Land sources added. The 30 questions guided the fixes, so the new agent must be reported on
`results/human/home_land_questions.csv` instead. Not measured yet.

### Limits to state in the report
- Known wrong answer: "বিধবা ভাতা পেতে বয়স কত হতে হবে?" does not show the right clause (Gazette of 2025, clause C0014) among the
  five. It is not repaired, because nearly the same question is in the held-out set and nothing may be tuned on that set.
- Gold is the source clause of an LLM-drafted question; no question is human-verified yet.
- The 41 typo pairs mix 27 dev and 14 held-out pairs. Held-out only: Unmochon 13->10, Hybrid+reranker 13->9,
  BGE-M3 10->7, mE5 11->6, Hybrid 11->7, BM25 9->2, LaBSE 3->1 (of 14).
- Settings were chosen on dev, but held-out was scored in four runs while the design changed (Unmochon Hit@1:
  v2 30/53, v3 24/53, v4 30/53, v5 35/53). It is not a once-only test.
- The Unmochon row was scored by the evaluation script. The app uses the same `rerank.py`, but a run through
  the full app (with its translation step) has not been scored.
- Without a GPU the app reranks the top 10 + 10 candidates instead of 30 + 30 (`CPU_POOL`). From the saved v5 results:
  dev Hit@1 61/112 instead of 65/112, held-out 35/53 in both. Table 1 is the 30 + 30 system.
  `RERANK_INT8=true` (8-bit reranker) stays off until `python -m unmochon_live speed-test` has been checked.
- `citation_audit_sheet.csv` in v5 was made from the old two-stage search, not from the reranker;
  use `results/human/citation_audit.csv`.

## Commands (Windows cmd, laptop without GPU)
In every new window, after activating the env:
```
set HF_HOME=G:\Capston\Unmochon\model_cache\huggingface
set HF_HUB_CACHE=G:\Capston\Unmochon\model_cache\huggingface\hub
set TRANSFORMERS_CACHE=G:\Capston\Unmochon\model_cache\huggingface\hub
set CHROMADB_DIR=C:\unmochon_cache\chromedb_v3
set BM25_INDEX_PATH=C:\unmochon_cache\bm25_index_v3.pkl
set EMBED_MODEL=BAAI/bge-m3
set TOKENIZERS_PARALLELISM=false
set OMP_NUM_THREADS=4
```
- Env: `G:\Conda\condabin\conda.bat activate E:\unmochon_env` (chromadb 1.5.9). Never open the index from
  `G:\Capston\Unmochon\.conda`: another chromadb version may upgrade the database.
- Tables: `python benchmarks/dataset300/show_results.py results\poster_eval_v5 --others results\other_labse results\other_e5`
- Another embedding model: `python benchmarks/dataset300/eval_known_item.py --skip-app --out-dir results\other_x --emb-cache results\other_models\emb_cache --extra-models <model>`
- App: `set PYTHONPATH=src` then `python run_unmochon.py` -> http://127.0.0.1:8000 (Ollama running for Banglish)

### The app on the laptop, the large models on Colab (`start_laptop.bat`)
The laptop has too little memory for the models (it froze for an hour on 30 December). `colab/model_server.ipynb` runs BGE-M3, the
reranker, NLLB, two speech models and Ollama on a Colab graphics card and prints a private address; `start_laptop.bat` asks for it (`MODEL_SERVER`,
`src/unmochon_live/remote.py`). Index, search rules, PDFs, highlight, voice and websites stay on the laptop.
- Same models, same library versions, same threshold, and the 30 + 30 candidates of the evaluation. Checked on 30 December with the
  real models on one computer, inside the app against through the server: 5 dev questions, same clauses, order and scores
  (largest difference 0). Half precision, which the graphics card uses as in the evaluation, moved 22 scores by at most 0.001.
  The server does not start if its scores on two fixed pairs differ from the reference by more than 0.01.
- Without a connection the search stops with a message; nothing weaker takes over. Two addresses can be pasted (two Colab
  accounts); the second is used when the first stops answering.
- The questions leave the laptop: they go through a tunnel to Colab. Free Colab can end a session at any time.
- On 30 December the laptop could not reach a new Cloudflare address (`ConnectError`, probably the name lookup). Since then the app also
  asks the public name servers 1.1.1.1 and 8.8.8.8 and tries for two minutes. That was not enough on the laptop (`getaddrinfo failed`), so it now also
  connects to a Cloudflare entry point by its number, with the certificate checked for the name, and prints why each way failed. `BACKUP = True` in cell 2 of the notebook opens a second
  address (localhost.run). It is off because it uses ssh, and free Colab may stop sessions that do.
- `MODEL_SERVER` empty (Colab, uni PC): the models run in the app as before.

### Hard questions
- `python benchmarks/dataset300/hard_test.py` sends 42 hard questions (situations, calculations, exceptions, two versions,
  Banglish, English, spelling, traps, website services) through the whole app and writes `results/hard_test.csv`.
  It is a development test: bugs are fixed after it, so its score is never reported as a held-out result.
- The 300-question evaluation calls the search directly and never tested the router. Bugs found there on 25 December:
  "ভিজিডি" matched the police alias "জিডি"; a policy question naming two services was not searched; "এখন" was read as
  a request for the newest information.

### Laptop lessons
- Heavy runs go to Google Colab: `python colab/pack.py` makes the zip for Google Drive, `colab/unmochon_colab.ipynb` runs it.
  With a GPU the app reads 30 + 30 candidates; cell 5b repeats the hard test with the laptop's 10 + 10.
- `python -m unmochon_live save-pages` keeps copies of the official pages (it uses Edge for JavaScript sites); a copy
  younger than 24 h is used without visiting the site. Run it on the morning of a demo.
- The PT-NLI working files (`C:\unmochon_cache\candidates`) are not on the laptop and must be regenerated (scripts 01, 02, 02b, 03s).
- One Python process on the index at a time; two give "pool timed out while waiting for an open connection".
  Check with `tasklist | findstr /i python`.
- Set `CHROMADB_DIR` explicitly; without it a script once opened an empty database.
- Load at most one extra big model per run (memory). Without `--emb-cache` the clauses are re-encoded (about 1 h).
- The cross-encoder reranker is slow on CPU; avoid full reranker re-runs. Do not start the app without `start_laptop.bat` there.
- The PT-NLI scripts read `UNMOCHON_CHROMA` (default `C:\unmochon_cache\chromedb_v3`), not `CHROMADB_DIR`.

- Human sheets: `show_results.py results\poster_eval_v5 --make-sheets results\human` writes them (never overwrites);
  score with `--gold results\human\gold_check.csv --audit results\human\citation_audit.csv --engines results\human\engine_compare.csv`

## Open items (code and measurements by 31 December, report by 15 January)
1. App check on the laptop with `start_laptop.bat` (Bangla, Banglish, English, highlight, voice, warning) with measured response time.
   The console must not print "reranker not loaded": the app then silently uses the weaker old search.
2. Fill `results/human/` (see its README): gold check (53), citation audit (35), search engines (30), new Home/Land
   questions (30), then `eval_web.py --questions results\human\home_land_questions.csv --out-dir results\web_eval_v2`.
   Home and Land are answered from official websites; they are not in the 14,906-clause index, so Table 1 stays valid.
3. `benchmarks/dataset300/cancelled_rate.py` on the real index (dev questions), then with `--compare`.
   `python -m unmochon_live.history`, check `results/human/rule_changes_to_check.csv`, then `--read --by NAME`.
4. User study promised in the first report: `docs/USER_STUDY.md`, `benchmarks/user_study.py` (each person solves three tasks with Unmochon
   and three with Google, then the SUS). Agreement of two people on one sheet (kappa): `show_results.py --agree SHEET SHEET_2`.
5. Future work (decided 30 December): PT-NLI contradiction detection. The method and code are in the repository, but the
   pairs are not human-labelled, so the report gives no accuracy for it. The same goes for contradictions in GovKG.
6. README "how to run", then final report, demo script, viva sheet. The abstract must say
   BGE-M3 + cross-encoder reranker, and name PT-NLI only as future work.

Rules: no invented numbers; nothing tuned on held-out questions; never commit the Google Form export
(e-mails), `.env`, `.pkl`, `.wav`, `.npy`, `model_cache/`; explain in simple step-by-step language.

## Hard test, first Colab run (26 Dec 2026, development questions)
- 42 questions, same verdicts with pool 30+30 and 10+10. Before the fixes below: 19 of the 32 questions with a known
  clause came back below the confidence threshold; traps 5/5 and website questions 3/3 were right.
- Fixes: Banglish and spelling are repaired with the documents' own words (`src/unmochon_live/spelling.py`, no AI model);
  an unsure search is tried once more (English original, or repaired spelling) and the surer result is kept; text in old
  Bangla fonts is not offered as an answer; the unsure message now points to the clauses shown.
- `hard_test.py --dev ...` checks these on the dev questions. The threshold is unchanged. The app therefore does slightly
  more than the system in the poster table; that table is not re-measured on held-out questions.
- PT-NLI run of the same day: 210,877 pairs, 6,562 kept; v2 flags 82 (T1 12, T2 68, T3 2).
- Second Colab run (pool 10+10): the right clause was among the five shown for 25 of the 32 hard questions (9 first, 4 top 5,
  5 first and 7 top 5 with the "not certain" message). Dev questions, right clause among the five: Bangla 89/119,
  English 78/119, spelling and Banglish 14/29; questions without an answer in the documents handled correctly: 33/35.
  In this run the spelling and Banglish repair was off by mistake (wrong attribute name, since fixed), so the spelling and
  Banglish numbers are the "before" values. All are development numbers, not held-out results.
- Third Colab run (pool 10+10, repair on). Right clause among the five shown: hard questions 29/32, spelling and Banglish
  dev 19/29 (14/29 before), Bangla dev 89/119 (unchanged). No answer in the documents: 33/35 and traps 5/5.
- Threshold checked on these development questions and kept at 0.7676: at 0.55 six more hard questions would be confident
  (19 instead of 13 of 32 with the right clause), but wrongly confident answers rise from 2/40 to 4/40.

## App changes, 30 December 2026
- Official websites: both names of a service are searched, the closest official text is shown even when it is not certain, and
  the passage opens in a reading page with the answer line highlighted (5 colours).
- Language switch on every page. English mode translates the shown text by machine; fee amounts are copied, not translated,
  and a warning appears if any number differs.
- Explanations are written by Ollama from the official text, separately in Bangla and English (up to 3 tries). A number that is
  not in the text gives a warning; wrong wording is not detected. The panel does not say the text is written by AI (team decision).
- The translation model invents a sentence for a number alone ("১০." before an item became "The Bible is a book of wisdom.");
  numbers are now copied and never sent to it (`Translator.to_english`).
- Voice: `edge-tts` (bn-BD-NabanitaNeural), with the offline voice as fallback.
- Official-website search on the 30 old questions (development only, Colab, 30 December, version 21): permission asked 30/30,
  an official passage shown 19/30, 9 of them confident, all 19 from the right authority; NID, trade licence and TIN 0/10
  (sites not readable). Showing a passage does not mean it answers the question: the birth registration ones (score below
  0.04) were unrelated notices. Since then an uncertain passage needs a score of at least 0.05 (chosen on these questions).

## Cancelled-rule check (30 December 2026)
`src/unmochon_live/cancelled.py` reads every clause for lines that cancel a dated law or policy ("... নীতিমালা/২০১৩ বাতিল বলে গণ্য হবে"),
finds the old document in the index (same year, at least half of the words of its name, in its title or first page) and lists the pairs.
No model is used. A person confirms each pair (`--confirm 1,3 --by NAME`); only confirmed pairs give a warning in the app, with the exact
line and a link to it. `data/cancelled_rules.json` holds the pairs, `results/human/cancelled_rules_to_check.csv` is the list to read.
Limits: only cancellations written in our documents with a name and a year; a law printed inside a collection PDF is found only by its
"নামে অভিহিত" clause. Many cancelling lines keep actions already taken under the old rule valid, so the app links to the line.
When no result comes from the newer document, the warning also quotes its clause that best answers the question, only if the reranker
score reaches the same threshold as the search (0.7676). The order of the results is not changed, so the measured search stays the same.

Document names on the page come from `data/shown_titles.json` (read from the documents' first pages and the metadata sheets) or are
tidied from the file name (`src/unmochon_live/titles.py`). The search still reads `data/doc_metadata.json`.

## Highlight on the source itself (30 December 2026)
A PDF opens in the PDF viewer with the line marked and the explain/listen panel on it. A website opens the same way at `/ui/page/<id>`
(`src/unmochon_live/web_page.py`): the server returns the page's own HTML with its design, without scripts and forms, plus the highlight and
the panel, because nothing can be added to somebody else's live site. A label gives the time it was read and a link to the live page.
The page's stylesheets are kept in the saved copy (`add_styles`), because e.g. msw.gov.bd lets browsers use them only on its own site.
A stored clause whose text is not on its web page (e.g. the page only offers a PDF) opens the live page instead.
`static/clause.html` is only used when there is neither a PDF nor a saved page.

`benchmarks/dataset300/cancelled_rate.py` counts, on the dev questions, how often the search returns a clause of a cancelled document.

## Rule history (30 December 2026)
The first report promised a knowledge graph with dated facts and an alert that shows both clauses when a rule has changed.
`src/unmochon_live/history.py` does this for numbers, without a model:
- `data/policy_editions.json` lists the policies that we have in more than one edition (23 policies, 52 editions, 55 documents).
  An official web page counts as an edition when it states its own, newer rules; a page that repeats an old policy belongs to that edition.
- Every line with a number and a unit is read. Two lines are the same rule when their words, without the numbers, are at least 60%
  alike (Dice coefficient of letter triples) and each is the other's best match. The 60% was chosen on Social Welfare only.
- Two checks need no answer key. A number written in digits and in words, ৫,০০০ (পাঁচ হাজার), must agree; if not, the words are used
  (OCR reads ৪ as 8). A row of an official allowance table must add up: people x taka x 12 = budget, within 3%.
- `results/human/rule_changes_to_check.csv`: a person answers Y or N for every edition pair, change and table. Only Y is shown in the app.
- The app adds an edition label and a box with the editions side by side; each opens its PDF at the line. The order of the results does
  not change, so Table 1 stays valid. `/changes` lists every checked change.
- To report: share of Y per ministry (Agriculture and Disaster Management were not used for choosing anything), how many of the changes
  that the team had written by hand were found (printed by the command), and `cancelled_rate.py --compare` for questions about two editions.
Limits: numbers only, no change of meaning (that is PT-NLI, future work); the old English laws cannot be compared with their Bangla
successors; a rule that was reworded a lot is not found; "latest" means the latest in our collection, not a legal opinion.

## The marked line (30 December 2026)
The line of a clause that the page and the PDF mark is now chosen by the reranker (`original.py`, `_answer_lines`), one short extra call per
search; before, the browser took the line with the most words of the question. The order of the results does not change.
`benchmarks/dataset300/answer_line.py`, questions whose review hint names a number, correct clause given, right = the line holds such a number:

| | Most words | Reranker | Gained / lost | p (McNemar) |
|---|---|---|---|---|
| Development, Bangla (50) | 36 | 40 | 5 / 1 | 0.2188 |
| Development, English (50) | 33 | 41 | 11 / 3 | 0.0574 |
| Held-out, Bangla (31) | 21 | 26 | 5 / 0 | 0.0625 |
| Held-out, English (31) | 22 | 25 | 4 / 1 | 0.3750 |

The method was chosen on the development questions; held-out was run once, afterwards. Better in all four rows, not significant in any
at 5%. The hints were written by the model that drafted the questions. `citation_audit.csv` judges the marked line by hand.

## First report: planned and built (30 December 2026)
| Planned (Table 4.1) | State |
|---|---|
| D2 to D5 collection, OCR and layout | built (LiLT for Social Welfare, rules for Agriculture and Disaster Management) |
| D6 BanglaBERT entity model, F1 of 0.75 | not built; rules read the numbers, digits are checked against the number in words |
| D7 knowledge graph with dates | built; dates cover the policies with several editions (`data/policy_editions.json`) |
| D8 hybrid search with reranker | built and measured |
| D9 contradiction module | built for cancelled rules and changed numbers; contradictions in meaning (PT-NLI) are future work |
| D10, D11 whole system on the whole collection | built |
| D1 agreement of two people (kappa) | tool ready, second person still to label |
| D12 user study, 30 people | kit ready (`docs/USER_STUDY.md`), not run |
| D13 open release | partly |

## PDF viewer (30 December 2026)
- Highlight on scanned pages: the model server reads the page (Tesseract, 200 dpi) and the results page asks for the first three results
  early, so the laptop does no text recognition. Without the new notebook the app falls back to the OCR of the laptop, if installed.
- The quote for the PDF is cut out of the clause as it stands; before, very short sentences were left out and nothing was marked.
- The decoders of PDF.js 6.2.108 (`wasm/`, from the npm package pdfjs-dist, same build) and its texts in English and Bangla (from
  ng2-pdfjs-viewer 26.8.0) were missing. Test scan in JPEG2000, page drawn: 6.4 s without the decoder, 1.5 s with it (cloud computer).
- When the language model gives no answer, no explanation is shown. The ready-made sentences said wrong things about some clauses.
- The panel can be moved and resized. The note about different numbers in the translation was removed on request; `numbers_ok` is still
  in the answer of the server.
- At the start the app tries the explanation and the page reading on Colab and says what is wrong (for example an old notebook). With the
  models on Colab the model of the notebook is always used, whatever `.env` says, also for Banglish questions.
- An answer line that is the heading of a list with its first rule ("৩। যোগ্যতা ৩.১ …") now brings the whole list to the PDF: highlight, text,
  translation, explanation and voice (`whole_rule`, at most 1,800 letters). An answer inside a list stays one rule. The results page and
  the search are unchanged. Of 8,358 lines of the Social Welfare clauses, 410 get longer.
- The three example questions of the home page follow the last questions of the same browser tab. While something is typed, the search box
  of both pages opens a list of matching questions (`ui/static/questions.json`, 67). 55 are practice questions that the app answered with
  the right clause first (run poster_eval_v5), 9 are from the web question list, 3 were there before. None is held-out and none is in the
  user study.
- Ask by voice (microphone in the search box, both pages), in Bangla or English without choosing. The question is recorded until the
  speaker is silent (at most 28 seconds) and goes to the Colab server; the recording is not kept. There `openai/whisper-large-v3-turbo` (MIT)
  decides between the two languages and writes down English; Bangla is written down by `bengaliAI/tugstugi_bengaliai-asr_whisper-medium`
  (Apache-2.0). They are loaded last, need 2.7 GB of free memory on the graphics card and take turns there if both do not fit. The browser
  (Web Speech API; Chrome sends the voice to Google) listens too, in Bangla: it is used if the server does not answer, and then English comes
  out in Bangla letters. On phones only one of the two listens. Without speech recognition in the browser there is no button.
  Which language (30 December, public recordings; English only if its share among all languages is above 0.9, a limit chosen on these same
  clips): 22 of 23 English sentences by 13 Bangladeshi speakers (basr18) and 43 of 44 Bangla clips were recognised; the wrong Bangla one is
  in the Sylhet dialect. Words wrong in the English sentences: 36 of 315 = 11.4%. They were read aloud and are not policy questions.
  Measured on 30 December on a computer without graphics card, public recordings, words wrong (inserted, missing or different, spelling
  included): 12 sentences read aloud (FLEURS) 21 of 156 = 13.5%, 11 customer-service sentences (made by a computer voice) 10 of 186 = 5.4%,
  11 recordings in regional dialects (Ben-10) 146 of 196 = 74.5%. The regional model of the same group had 16.7%, 7.0% and 63.8%. So
  standard spoken Bangla works and strong dialects do not. The recordings may have been in the training data of the models, no clip is a
  question about a policy, and Chrome was not measured, so nothing is known about which of the two is better.
- Accessibility panel on every page, also over the PDF and the copy of a website (`ui/static/access.js`, `access.css`): larger text (up to
  175%), black and white, dark page, large cursor, links and titles marked, reading guide, more space between lines, calm page without
  movement. It works with the keyboard and is kept in the browser. It has not been tested with disabled or autistic users.
- Landing page at `/` (`ui/templates/landing.html`, `ui/static/landing.css`, `landing.js`, pictures in `ui/static/landing/`). Its "Unmochon Search"
  button opens the search page, `/search`; the link to the changes is on the landing page only. What it shows is real:
  - one dot for each of the 14,906 clauses. Their colour is the ministry, their place on the map means nothing;
  - the magnifying glass shows page 6 of the Family Card guideline of 2026 (msw.gov.bd). The yellow lines were set by hand, and the page says that
    the example is prepared;
  - the old and new old-age allowance are the pairs SW_001, SW_002 and SW_004 that the team wrote down by hand (`data/benchmark/contradictions_seed.json`).
  Font of the headings: Tiro Bangla (SIL OFL, `fonts/LICENSES.txt`). Map: Natural Earth (public domain).
- Dark and light mode on every page (button beside the language, `unmochon-theme`); it replaces the inverted "dark page". The accessibility
  button can be dragged anywhere, or moved with the arrow keys.
- "Did you mean" on the results page, for typed and spoken questions (`Speller.suggest`, `/ui/meant`; no AI model). A word that neither the
  documents nor a list of everyday words knows is replaced by the nearest common word, and the reader may click the new question; the search
  itself is not changed. If the browser heard something else than our speech model, that is offered too. Everyday words: wordfreq 3 by Robyn Speer
  (`everyday_words.txt.gz`, CC BY-SA 4.0, shortened to the most common 60,000 Bangla and 27,476 English words).
  The limits were chosen on development questions, with the words of the Social Welfare clauses and a sample of the others (the full index
  is only on the laptop): a suggestion for 0 of 164 correct Bangla and 1 of 164 correct English questions; with one letter spoiled at random,
  171 of 304 Bangla words were put right, 80 got no suggestion and 53 another word (English 261, 45 and 5 of 311). A wrong word that is a
  real word (বিজ for বীজ) is not noticed. Asking by voice was tested with a simulated microphone and browser service, not with real voices.
- The website can be installed as an app (`app.webmanifest`, `sw.js`) on Windows, Chromebook, Android and iPhone. The app holds no documents and
  no models: it needs the laptop and Colab running, and otherwise says so. `start_phone.bat` opens an https address that leads to
  the laptop (`src/unmochon_live/phone.py`) and shows it on the laptop at `/phone` as a QR code, which also contains the access key
  (`phone_key.txt`, not in Git; kept for 30 days per device). Cloudflare's quick tunnel needs no account but gives a new address at every
  start, so an installed icon stops working then; with Tailscale (Funnel) installed and signed in the address stays the same. The pages pass
  through the servers of Cloudflare or Tailscale. Tested with a simulated phone and a program that pretends to be the tunnel; not with a
  real tunnel or phone.
- New computer: `setup.bat` (`scripts/setup.py`) makes `.venv`, unpacks `unmochon_data_*.zip` and writes `.env`; `python scripts/setup.py --pack`
  makes these files on a computer where the app works. Tested on Linux with a small index; the `.bat` file itself not yet on Windows.
- Public website: `python scripts/public_site.py` writes the landing page as plain files to `site/`, for a free host such as Cloudflare Pages.
  Search, sign-in, installing and the list of changes need the app and are taken out; the page says so.
- A suggestion or example clicked in English stays English in the search box; the stored documents are searched with the same question in
  Bangla, which is the version that was tested.
