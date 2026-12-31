import importlib.util
import zipfile

import pytest

from original_paths import PROJECT_ROOT

spec = importlib.util.spec_from_file_location("first_setup", PROJECT_ROOT / "scripts" / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


def test_index_and_pdfs_reach_another_computer(tmp_path, monkeypatch):
    for key in ("CHROMADB_DIR", "BM25_INDEX_PATH", "RAW_PDF_DIR", "WORD_BOX_DIR"):
        monkeypatch.delenv(key, raising=False)
    old, new, index = tmp_path / "old", tmp_path / "new", tmp_path / "elsewhere"
    for path, text in ((index / "chroma.sqlite3", "db" * 900), (index / "a" / "data.bin", "v" * 900), (old / "data/bm25_index.pkl", "words"),
                       (old / "data/raw_pdfs/SW/নীতি.pdf", "pdf"), (old / "data/doc_metadata.json", "titles"), (old / "data/dev/প্রশ্ন.json", "bn"),
                       (old / "data/chromedb/chroma.sqlite3", "an older index"), (old / "data/Form Responses 1.xlsx", "private"),
                       (old / "data/tts_cache/a.mp3", "private"), (old / ".env", f"CHROMADB_DIR={index.as_posix()}\nGEMINI_API_KEY=private")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    new.mkdir()
    names = [n for p in setup.pack(old, new) for n in zipfile.ZipFile(p).namelist()]
    assert "data/doc_metadata.json" in names and len(names) == len(set(names)) == 5  # without the PDF, the form answers and the sound
    parts = setup.pack(old, new, part=1000, pdfs=True)
    assert len(parts) > 1 and all(b"private" not in zipfile.ZipFile(p).read(n) for p in parts for n in zipfile.ZipFile(p).namelist())

    with zipfile.ZipFile(new / "unmochon_data_9.zip", "w") as z:  # a file that does not belong there
        z.writestr("start_laptop.bat", "x")
        z.writestr("data/raw_pdfs/../../../outside.txt", "x")
    (new / "data").mkdir()
    (new / "data/bm25_index.pkl").write_text("mine")
    assert setup.unpack(new, [new]) == 5
    assert (new / "data/chromedb/a/data.bin").read_text() == "v" * 900 and (new / "data/raw_pdfs/SW/নীতি.pdf").exists() and (new / "data/dev/প্রশ্ন.json").exists()
    assert (new / "data/bm25_index.pkl").read_text() == "mine"  # never overwritten
    assert not (new / "start_laptop.bat").exists() and not (tmp_path / "outside.txt").exists()
    assert setup.unpack(new, [new]) == 0


def test_no_package_without_an_index(tmp_path, monkeypatch):
    monkeypatch.delenv("CHROMADB_DIR", raising=False)
    with pytest.raises(SystemExit, match="index was not found"):
        setup.pack(tmp_path, tmp_path)


def test_example_settings_name_the_model_of_the_index():
    assert "\nEMBED_MODEL=BAAI/bge-m3\n" in (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
