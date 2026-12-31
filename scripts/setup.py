"""Unmochon on a new computer. setup.bat runs this; an existing .env, index or PDF is never overwritten.

  python scripts/setup.py          installs the packages, unpacks unmochon_data_*.zip, writes .env and checks everything
  python scripts/setup.py --pack   on a computer where Unmochon already works (close the app first): makes unmochon_data_*.zip with
                                   everything that is not in Git: the folder data and the search index, but not the original PDFs
  python scripts/setup.py --pack --pdfs   the same with the original PDFs
"""
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PART = 1_900_000_000  # many ways of sending a file stop at 2 GB
CLAUSES, DOCUMENTS = 14906, 523
# place in the project, setting in .env that can name another place
DATA = (("data/chromedb", "CHROMADB_DIR"), ("data/bm25_index.pkl", "BM25_INDEX_PATH"), ("data/raw_pdfs", "RAW_PDF_DIR"),
        ("layout_analysis/data/word_boxes", "WORD_BOX_DIR"), ("docs/long_filename_mapping.json", None),
        ("data", None))
# in the folder data, but made again by the app, only needed to build the index, or private
SKIP = ("raw_pdfs", "chromedb", "tts_cache", "pdf_cache", "candidates", "processed_jsonl", "stage6_workspace", "research_runs")
PRIVATE = (".pkl", ".wav", ".npy", ".zip", ".key.jsonl", ".env")


def pack(root: Path, out: Path, part=PART, pdfs=False) -> list[Path]:
    from dotenv import dotenv_values
    from filelock import FileLock, Timeout
    env = {**dotenv_values(root / ".env"), **os.environ}
    try:
        lock = FileLock(str(root / ".database.lock"), timeout=0).acquire()
    except Timeout:
        raise SystemExit("STOP: Unmochon is running. Close its black window, then try again.") from None
    with lock:
        files = []
        for place, key in DATA:
            if key == "RAW_PDF_DIR" and not pdfs:
                continue
            source = (root / ((key and env.get(key)) or place)).resolve()
            found = [(source, place)] if source.is_file() else [(p, f"{place}/{p.relative_to(source).as_posix()}") for p in sorted(source.rglob("*")) if p.is_file()]
            if place == "data":
                found = [(p, name) for p, name in found if not name.split("/")[1].startswith(SKIP)
                         and not p.name.lower().endswith(PRIVATE) and "responses" not in p.name.lower()]
            print(f"{len(found):>7} files  {place}   from {source}")
            files += found
        names = {name for _, name in files}
        if not {"data/chromedb/chroma.sqlite3", "data/bm25_index.pkl"} <= names:
            raise SystemExit("STOP: the search index was not found. Check CHROMADB_DIR and BM25_INDEX_PATH in .env.")
        for old in out.glob("unmochon_data_*.zip"):  # of an earlier run
            old.unlink()
        parts, z = [], None
        for source, name in files:
            if z is None or z.fp.tell() + source.stat().st_size > part:
                if z:
                    z.close()
                parts.append(out / f"unmochon_data_{len(parts) + 1}.zip")
                z = zipfile.ZipFile(parts[-1], "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False)
            z.write(source, name)
        z.close()
    return parts


def unpack(root: Path, folders) -> int:
    count, allowed = 0, tuple(place for place, _ in DATA)
    for package in sorted({p.resolve() for f in folders for p in f.glob("unmochon_data*.zip")}):
        print("Unpacking", package, flush=True)
        with zipfile.ZipFile(package) as z:
            for info in z.infolist():
                if info.is_dir() or not any(info.filename == a or info.filename.startswith(a + "/") for a in allowed) or ".." in info.filename:
                    continue
                target = root / info.filename
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    half = target.with_name(target.name + ".part")  # a stopped run leaves no half file behind
                    with z.open(info) as a, open(half, "wb") as b:
                        shutil.copyfileobj(a, b)
                    half.replace(target)
                    count += 1
    return count


def main():
    if not (3, 11) <= sys.version_info[:2] < (3, 13):
        raise SystemExit(f"STOP: this is Python {sys.version.split()[0]}. Install Python 3.12, delete the folder .venv and start setup.bat again.")
    os.chdir(ROOT)
    print("1. Python packages (the first time this can take a long while) ...", flush=True)
    if subprocess.call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"]):
        raise SystemExit("STOP: the packages could not be installed. Read the red lines above; usually the internet or the disk space is the reason.")
    print("2. Data and search index ...", flush=True)
    print("  ", unpack(ROOT, (ROOT, Path.home() / "Downloads")), "new files")
    if not (ROOT / ".env").exists():
        shutil.copyfile(ROOT / ".env.example", ROOT / ".env")
        print("3. Settings written to .env")
    else:
        print("3. Settings: your .env is kept")
    check = ("import json; from unmochon_live.config import Settings; from unmochon_live.doctor import diagnose; print(json.dumps(diagnose(Settings.load())))")
    env = {**os.environ, "PYTHONPATH": "src", "PYTHONUTF8": "1"}
    answer = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, encoding="utf-8", env=env)
    if answer.returncode:
        raise SystemExit("STOP: the check failed.\n" + answer.stderr[-1500:])
    import json
    state = json.loads(answer.stdout.splitlines()[-1])
    print(f"4. Check\n   clauses in the index: {state['database_count'] or 0} (expected {CLAUSES})\n   word index: {'yes' if state['bm25_present'] else 'MISSING'}"
          f"\n   PDFs: {state['raw_policy_pdf_count']} (all: {DOCUMENTS})\n   search model: {state['embedding_model']}")
    if state["database_count"] != CLAUSES or not state["bm25_present"] or state["embedding_model"] != "BAAI/bge-m3":
        raise SystemExit("STOP: not complete. Put every unmochon_data_*.zip you got from the team into this folder and start setup.bat again.")
    if not state["raw_policy_pdf_count"]:
        print("   The search works without the PDFs. To open them with the marked line, put them into data\\raw_pdfs.")
    print("\nREADY. Next: README.md, part 'Start it'.")


if __name__ == "__main__":
    if "--pack" in sys.argv:
        for path in pack(ROOT, ROOT, pdfs="--pdfs" in sys.argv):
            print(f"OK: {path} ({path.stat().st_size / 1e6:.0f} MB)")
    else:
        main()
