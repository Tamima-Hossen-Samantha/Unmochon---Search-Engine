"""Make unmochon_colab.zip (code + search index) for colab/unmochon_colab.ipynb. Close the app first.

  python colab/pack.py
  python colab/pack.py --pdfs    makes unmochon_pdfs.zip instead: the PDFs and their saved word positions, so that
                                 Colab opens the real PDF with the highlight

Only the folders below are packed. The Gemini key, .env, PDFs, spreadsheets and results/human stay on this computer;
the zip gets a new .env with file locations only.
"""
import subprocess
import sys
import zipfile
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
CODE = ("src/", "UI/", "chatbot/", "scripts/", "integrations/", "benchmarks/", "config/", "data/dataset300/",
        "data/pt_nli/", "data/web_eval/", "data/doc_metadata.json", "data/cancelled_rules.json", "data/shown_titles.json",
        "pyproject.toml", "requirements.txt", "original_paths.py", "layout_analysis/",
        "DATE_eXTRACTION/")
NEVER = (".xlsx", ".pkl", ".wav", ".npy", ".zip", ".pdf")

env = dotenv_values(ROOT / ".env")
if "--pdfs" in sys.argv:
    pdfs = (ROOT / (env.get("RAW_PDF_DIR") or "data/raw_pdfs")).resolve()
    boxes = (ROOT / (env.get("WORD_BOX_DIR") or "layout_analysis/data/word_boxes")).resolve()
    out, count = ROOT / "unmochon_pdfs.zip", [0, 0]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for i, (folder, kind, place) in enumerate(((pdfs, ".pdf", "data/raw_pdfs/"), (boxes, ".json", "layout_analysis/data/word_boxes/"))):
            for p in folder.rglob("*") if folder.is_dir() else ():
                if p.is_file() and p.suffix.lower() == kind:
                    z.write(p, place + p.relative_to(folder).as_posix())
                    count[i] += 1
        if (ROOT / "docs/long_filename_mapping.json").exists():
            z.write(ROOT / "docs/long_filename_mapping.json", "docs/long_filename_mapping.json")
    if not count[0]:
        raise SystemExit(f"STOP: no PDFs in {pdfs}. Send this output to Claude.")
    raise SystemExit(f"OK: {out} ({out.stat().st_size / 1e6:.0f} MB, {count[0]} PDFs, {count[1]} pages with word positions)")
chroma = (ROOT / (env.get("CHROMADB_DIR") or "data/chromedb")).resolve()
bm25 = (ROOT / (env.get("BM25_INDEX_PATH") or "data/bm25_index.pkl")).resolve()
model = env.get("EMBED_MODEL") or ""
if "bge-m3" in model:  # also when .env has a folder on this computer
    model = "BAAI/bge-m3"
print("search index:", chroma, "\nBM25 index:  ", bm25, "\nmodel:       ", model)
if not (chroma / "chroma.sqlite3").exists() or not bm25.exists() or model != "BAAI/bge-m3":
    raise SystemExit("STOP: these are not the BGE-M3 index files. Send this output to Claude.")

listed = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-co", "--exclude-standard", "-z"],
                        cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
files = [f for f in listed if f.startswith(CODE) and not f.lower().endswith(NEVER)
         and not Path(f).name.startswith((".env", ".gemini")) and (ROOT / f).is_file()]
missing = {"requirements.txt", "pyproject.toml", "data/dataset300/hard_questions.jsonl"} - set(files)
if missing:
    raise SystemExit(f"STOP: missing {missing}. Extract the newest update zip first.")
out = ROOT / "unmochon_colab.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
    for f in files:
        z.write(ROOT / f, "code/" + f)
    for p in chroma.rglob("*"):
        if p.is_file():
            z.write(p, "index/chroma/" + p.relative_to(chroma).as_posix())
    z.write(bm25, "index/bm25_index.pkl")
    z.writestr("code/.env", "\n".join([
        "CHROMADB_DIR=/content/unmochon/index/chroma", "BM25_INDEX_PATH=/content/unmochon/index/bm25_index.pkl",
        "CHROMA_COLLECTION=" + (env.get("CHROMA_COLLECTION") or "unmochon_clauses"), "EMBED_MODEL=" + model,
        "EXPLANATION_PROVIDER=ollama", "OLLAMA_MODEL=qwen2.5:7b-instruct", "ENABLE_WEB_SEARCH=true", ""]))
print(f"OK: {out} ({out.stat().st_size / 1e6:.0f} MB, {len(files)} code files)")
