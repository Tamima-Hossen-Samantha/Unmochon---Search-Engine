# Unmochon (উন্মোচন)

Search in Bangladesh government policies. You ask a question in Bangla, English or Banglish (Bangla in English letters). Unmochon finds the
clause that answers it, opens the original PDF at that page and marks the line.

It covers 523 documents (14,906 clauses) of the ministries of Social Welfare, Agriculture and Disaster Management. For other services, such as
NID, passport or land, it asks for your permission and then reads official `.gov.bd` websites.

Capstone project, Department of CSE, University of Liberal Arts Bangladesh (ULAB).

![The search page](docs/pictures/search.webp)

**Contents:** [Set it up](#set-it-up) · [Start it](#start-it) · [Phone](#use-it-on-a-phone) · [How a search works](#how-a-search-works) ·
[The other parts](#the-other-parts) · [How the index was made](#how-the-index-was-made) · [Folders](#folders) · [Results](#results) ·
[Limits](#limits) · [Tests](#tests) · [Problems](#when-something-does-not-work) · [Rules for the team](#rules-for-the-team)

## Set it up

Do this once, in this order. It needs Windows 10 or 11, internet and several GB of free disk space. No graphics card is needed.

You need two things from the team: access to this repository, and the data file `unmochon_data_1.zip` (if there are more parts, all of them).
The folder `data`, the search index and the PDFs are too large for Git, so they are sent separately. You do **not** have to build the index again.

**1. Install Python 3.12.** Download the [Windows installer (64-bit)](https://www.python.org/downloads/release/python-31210/) and tick **Add python.exe to PATH**
on its first page. Python 3.13 and newer do not work. Check it in a new `cmd` window:

```bat
py -3.12 --version
```

It must answer `Python 3.12` and a number. Other Python versions on the computer do not matter.

**2. Get the code.** Install [Git](https://git-scm.com/download/win), then:

```bat
cd /d C:\
git clone https://github.com/Tamima-Hossen-Samantha/Unmochon---Search-Engine.git Unmochon
```

Git opens the browser once to sign in to GitHub. Without Git: on the GitHub page **Code > Download ZIP**, then extract it. Use a short path without OneDrive, such as
`C:\Unmochon` or `D:\Unmochon`; some file names are long and Windows stops at 260 letters.

**3. Add the data.** Copy `unmochon_data_1.zip` into the project folder, next to `setup.bat`. Do not unzip it.

**4. Start the setup.** Double-click `setup.bat`. It installs the Python packages, unpacks the data, writes the settings file `.env` and checks everything. The first time
can take a long while. At the end it must say:

```text
   clauses in the index: 14906 (expected 14906)
   word index: yes
   PDFs: 0 (all: 523)
   search model: BAAI/bge-m3
   The search works without the PDFs. To open them with the marked line, put them into data\raw_pdfs.

READY. Next: README.md, part 'Start it'.
```

If it says `STOP`, the same line says what is missing. Correct it and start `setup.bat` again; it never overwrites your files.

**5. The PDFs (only if you want to open them in the app).** Ask for the folder `raw_pdfs` and put it at `data\raw_pdfs`, with its subfolders as they are.

## Start it

Do this every time. The search uses large AI models. Most laptops do not have the memory for them, so the models run for free on Google Colab and everything else runs
on your computer.

1. Open <https://colab.research.google.com> and sign in with a Google account. Choose **File > Upload notebook** and take `colab/model_server.ipynb` from the project folder.
2. **Runtime > Change runtime type > T4 GPU > Save**, then **Runtime > Run all**. The first time it downloads about 17 GB, so it takes a while.
3. Wait for `COPY THIS LINE` and copy the whole line after it. Keep the browser tab open.
4. Double-click `start_laptop.bat`, paste the line (right-click) and press Enter. Wait for `Unmochon search UI: http://127.0.0.1:8000`. Keep the black window open.
5. Open <http://127.0.0.1:8000>.

Test it with `বয়স্ক ভাতা পেতে আবেদনকারীর বয়স কত হতে হবে?` ("How old must an applicant be for the old age allowance?"). The first result must give 65 years for men and
62 for women.

To stop, close the black window and choose **Runtime > Disconnect** in Colab. The line from Colab is new every time and works like a password, so do not post it anywhere.

<details>
<summary>With an NVIDIA graphics card (no Colab)</summary>

Tested with Colab's T4 (16 GB) and the university PC. `setup.bat` installs PyTorch without support for graphics cards, so change it once. Then install
[Ollama](https://ollama.com/download), get the language model and start:

```bat
.venv\Scripts\python -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu126
ollama pull qwen2.5:7b-instruct
.venv\Scripts\python run_unmochon.py
```

The first start downloads the models.
</details>

### Use it on a phone

Start `start_phone.bat` instead of `start_laptop.bat`. Your computer then shows a QR code; scan it with the phone. The computer and Colab must stay on.
In Chrome the site can be installed as an app from the browser menu.

## How a search works

```mermaid
flowchart TD
    Q[Question: typed or spoken] --> R{What is it about?}
    R -->|one of the three ministries| T[Into Bangla: NLLB for English,<br>words of the documents for Banglish]
    R -->|another service, e.g. passport| W[Ask permission]
    T --> B[BM25: same words]
    T --> D[BGE-M3: same meaning]
    B --> P[Candidates: 30 of the combined list RRF<br>+ 30 of BGE-M3]
    D --> P
    P --> X[Reranker reads question and clause together]
    X -->|score 0.7676 or more| A[Results]
    X -->|lower| L[Results with a 'not certain' warning]
    L --> W
    W -->|yes| G[Read official .gov.bd pages]
    A --> V[PDF opens at the page, answer line marked]
    G --> V2[Copy of the page opens, answer line marked]
```

| Step | What happens | Code |
|---|---|---|
| 1. Route | Decides between our documents and an official website by the words in the question | `src/unmochon_live/orchestrator.py`, `registry.py`, `config/sources.json` |
| 2. Language | English is translated into Bangla. Banglish and spelling mistakes are repaired with the words of the documents, without AI | `scripts/retrieval/translator.py`, `src/unmochon_live/spelling.py` |
| 3. Two searches | BM25 finds the same words, BGE-M3 the same meaning. Reciprocal Rank Fusion (RRF) joins both lists | `scripts/retrieval/search.py` |
| 4. Rerank (second stage) | `bge-reranker-v2-m3` reads the question with every candidate and gives a score. This decides the order | `src/unmochon_live/rerank.py`, `config/reranker.json` |
| 5. Sure or not | Below 0.7676 the clause is shown with a warning. The number was chosen on development questions only | `config/reranker.json`, `UI/app.py` |
| 6. Facts | Rules read ages, amounts and dates from the clause, and warn when two results disagree | `chatbot/scripts/ner.py`, `UI/app.py` |
| 7. The line | The reranker chooses the line of the clause that answers best; the PDF viewer marks it | `src/unmochon_live/original.py`, `UI/static/pdfjs/` |

`UI/app.py` holds the search itself, and `src/unmochon_live/` the web app around it. The first version had a second stage made of rules
(`src/unmochon_live/retrieval/two_stage.py`). The reranker took its place; the rules run only if the reranker cannot be loaded.

## The other parts

**Official websites.** Nothing is opened before the user agrees. The agent finds pages, reads only `.gov.bd` addresses and judges the passages with the
same reranker. The page opens as a labelled copy with the line marked. Code: `web.py`, `web_page.py`.

**Explain, translate, listen.** A panel on the PDF explains the clause in simple words (Ollama, `qwen2.5:7b-instruct`), translates it (NLLB) and reads it aloud
(edge-tts). Code: `clause_assist.py`, `UI/static/pdfjs/web/unmochon_tooltip.js`.

**Rule history.** 23 policies exist in more than one edition. Lines that state the same rule are paired and their numbers compared, for example
an allowance of 300 taka in 2013 and 650 taka in 2025. No AI decides this, and only changes that a person has confirmed are shown. Code:
`history.py`, `data/policy_editions.json`; page `/changes`.

**Cancelled rules.** Finds sentences that cancel an older policy and warns when an answer comes from the cancelled one. A person confirms these pairs too.
Code: `cancelled.py`.

**Voice.** The microphone records the question. On Colab one Whisper model tells Bangla from English and writes English, another writes Bangla. Code:
`colab/model_server.py`, `ui/static/app.js`.

**"Did you mean".** Offers a correction for a misspelled word and never changes the search by itself. Code: `spelling.py`.

**Accessibility.** Larger text, black and white, reading guide, larger cursor and no movement, on every page and on the PDF. Code: `ui/static/access.js`.

**Models on Colab.** With `MODEL_SERVER` set, the app sends texts to Colab and gets vectors, scores and sentences back. Index, PDFs and rules stay on the
computer. Code: `remote.py`, `colab/model_server.ipynb`.

**Knowledge graph.** `data/govkg/govkg.json` links ministries, programmes, documents and clauses. The search does not use it; only its rule history is shown
in the app. Code: `integrations/kg/`.

**Contradictions in meaning (PT-NLI): future work.** The code is in `src/unmochon_live/pt_nli/` and `benchmarks/pipeline/`, but nobody has checked its output yet, so
we report no accuracy.

Files without a folder are in `src/unmochon_live/`.

## How the index was made

You do not need to repeat this; the result is in the data file (`unmochon_data_1.zip`).

1. **Text:** the text of the PDF if it is good enough, otherwise OCR with Tesseract and then ApsisOCR (`scripts/ocr_pipeline/`).
2. **Layout:** headers, tables and signatures are separated from the rules. Social Welfare uses a trained LiLT model (`layout_analysis/`), the other two ministries
   use fixed rules (`scripts/chromadb_build/heuristic_filter.py`).
3. **Clauses:** each document is cut into clauses: Social Welfare 3,309, Agriculture 7,439, Disaster Management 4,158.
4. **Dates and titles:** read from the first pages and from our metadata sheets (`DATE_eXTRACTION/`, `data/*.xlsx`).
5. **Index:** BGE-M3 vectors in ChromaDB and a BM25 file (`scripts/chromadb_build/`).

## Folders

| Folder | What is in it |
|---|---|
| `src/unmochon_live/` | The app: server, website agent, explanations, rule history. Pages and design are in `ui/` |
| `UI/` | The search pipeline (`app.py`) and the PDF viewer (PDF.js) |
| `scripts/` | Search code (`retrieval/`), OCR, building the index, `setup.py`, `public_site.py` |
| `chatbot/scripts/` | Finds intents, ages, amounts and dates in a clause |
| `colab/` | Notebook and server for the models on Colab |
| `config/` | Reranker settings and the list of official websites |
| `data/` | Questions, metadata, editions, knowledge graph, index, PDFs. Not in Git: it comes from the data file |
| `benchmarks/dataset300/` | The 300 questions: evaluation and result tables |
| `results/` | Saved runs, and in `human/` the sheets that people fill |
| `tests/` | Automatic tests |
| `docs/PROJECT_STATUS.md` | The detailed log: every measurement, decision and open point. Read this second |

## Results

53 questions that were not used to choose any setting. Hit@1: the right clause is first. Hit@5: it is among the first five.

| System | Hit@1 | Hit@5 |
|---|---|---|
| BM25 | 32.1% | 50.9% |
| LaBSE | 7.5% | 15.1% |
| mE5-large | 34.0% | 69.8% |
| BGE-M3 | 43.4% | 71.7% |
| BM25 + BGE-M3 (RRF) | 41.5% | 69.8% |
| RRF + reranker | 58.5% | 83.0% |
| **Unmochon** | **66.0%** | **84.9%** |

On Hit@1 Unmochon is significantly better than BGE-M3 (McNemar, p = 0.0075). The difference to "RRF + reranker" is not significant (p = 0.2891).

To print the full tables from the saved run:

```bat
.venv\Scripts\python benchmarks\dataset300\show_results.py results\poster_eval_v5 --others results\other_labse results\other_e5
```

## Limits

- The 300 questions were drafted by an AI model and have not been checked by people yet (`results/human/`).
- These 53 questions were scored four times while the design changed, so this is not a once-only test.
- Explanations and translations are made by AI and can be wrong. The marked text of the PDF is what counts.
- The history covers changed numbers, not changed meaning. Cancelled rules are found only if a document of ours says so with name and year.
- Some official websites cannot be read by a program or are often offline.
- Standard spoken Bangla works; strong dialects mostly do not.
- Questions, voice recordings and pictures of scanned pages go to Colab. Text that is read aloud goes to Microsoft. When the website agent runs, the question goes to
  DuckDuckGo. In Chrome the microphone also sends the voice to Google. On a phone the pages pass through Cloudflare or Tailscale.

## Tests

```bat
.venv\Scripts\python -m pip install -e .[test,ocr]
.venv\Scripts\python -m pytest -q
```

They need the folder `data`, but no models. Tests of older parts whose files are not in Git are skipped.

## When something does not work

| You see | Do this |
|---|---|
| `STOP: this is Python 3.13` (or 3.14) | Install Python 3.12, delete the folder `.venv`, start `setup.bat` again |
| `Python was not found` | Install Python 3.12 as in step 1, close the window and start `setup.bat` again |
| `STOP: the packages could not be installed` | Check the internet and the free disk space, then start `setup.bat` again |
| `clauses in the index: 0` | The data file is missing. Put `unmochon_data_1.zip` and all other parts into the project folder, next to `setup.bat`, then start it again |
| A PDF does not open | The PDFs are not on this computer, see step 5 |
| `STOP: no graphics card` in Colab | Runtime > Change runtime type > T4 GPU, then Run all |
| The app cannot reach Colab | The Colab tab must be open and running. Wait two minutes or run the last cell again, and paste the new line |
| `reranker not loaded` | Do not use the app like this; it falls back to a weaker search. Close it and start again |
| The page still looks old | Ctrl + F5 |
| `pool timed out while waiting for an open connection` | Two programs use the index. Close all black windows and start one |

## Rules for the team

- Never commit the folder `data`, `.env`, keys, `phone_key.txt`, the index, model files, recordings or the Google Form answers (they contain e-mail addresses).
- Every number in the report comes from a run. Do not estimate.
- Choose settings on the development questions only, never on the 53 held-out ones.
- `style.css`, `index.html` and `results.html` are protected by a test. Put design changes into `results.css`, `landing.css` or `app.js`.
- Before you push: `git pull`, run the tests, then push.

To make the data file for the others, on a computer where the app works (close the app first):

```bat
python scripts\setup.py --pack
```

It writes `unmochon_data_1.zip` into the project folder: the folder `data` and the search index, without the PDFs. With `--pack --pdfs` the PDFs are in it too.

<!-- ## Licences of other work

PDF.js (Apache 2.0); fonts Noto Sans Bengali and Tiro Bangla (SIL OFL); everyday words from wordfreq (CC BY-SA 4.0); map from Natural Earth (public domain). The
models keep the licences of their makers; NLLB-200 is for non-commercial use only. The documents belong to the Government of Bangladesh. -->
