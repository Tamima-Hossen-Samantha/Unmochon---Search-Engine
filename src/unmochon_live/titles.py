"""Document names for the page. Many PDFs have a code as their name (SW_DA_2013_00_Policy_v1, 013-057).

data/shown_titles.json holds names taken from the documents' own first pages; other file names are tidied here.
For display only: the reranker reads doc_metadata.json itself, so the measured search stays the same.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

NAMES = Path(__file__).resolve().parents[2] / "data" / "shown_titles.json"
# what the first part of a Disaster Management file name stands for ("" = the rest of the name already says it)
GROUPS = [(r"Annual-Purchase_Plan", ""), (r"Baby[_ ]food", "শিশু খাদ্য"), (r"Budget_Related", ""), (r"Dry_Food", ""), (r"GO_Food", ""),
          (r"Disaster_Resistant_Housing", "দুর্যোগ সহনীয় বাসগৃহ"), (r"EGPP-Allocation", "ইজিপিপি বরাদ্দ"), (r"GR", ""),
          (r"ISEC_Project", "গ্রামীণ অবকাঠামো সংস্কার (কাবিখা-কাবিটা)"), (r"Purchase Plan", "ক্রয় পরিকল্পনা"),
          (r"Report-Submission", "প্রতিবেদন দাখিল"), (r"Sanction-Letter", "মঞ্জুরিপত্র"), (r"TR_Alloc", "টিআর বরাদ্দ"), (r"TR", "টিআর কর্মসূচি"),
          (r"Tent_Alloc", "তাঁবু বরাদ্দ"), (r"Various_Orders", ""), (r"Win?ter_Cloth", "শীতবস্ত্র")]


def _key(doc_id) -> str:
    return re.sub(r"\.pdf$", "", unicodedata.normalize("NFC", str(doc_id or "")).strip(), flags=re.I)


@lru_cache(maxsize=1)
def _names() -> dict:
    return {_key(k): v for k, v in json.loads(NAMES.read_text(encoding="utf-8")).items()} if NAMES.exists() else {}


def tidy(file_name: str) -> str:
    """A readable name from a file name."""
    name, group = _key(file_name), ""
    cut = len(name) >= 78  # longer file names are stored cut off
    name = re.sub(r"^(?:Copy of |\d{4}\.\d\d\.\d\d-\d+-\s*)", "", name)
    if name.startswith("DM_"):
        name = name[3:]
        for pattern, label in GROUPS:
            m = re.match(pattern + r"(?=$|[_ \W\u0980-\u09ff]|Cancel)", name, re.I)
            if m:
                name, group = name[m.end():], label
                break
    name = re.sub(r"_(?:old|latest|v\d+)(?=_|$)|~\d+$", "", name, flags=re.I)
    name = re.sub(r"(\d\d)_([A-Z][a-z]+)_(\d\d)", r"\1 \2 \3", name)  # 23_October_22
    name = re.sub(r"(1st)_(?=inst)", r"\1 ", name, flags=re.I).replace("Relife", "Relief")
    name = re.sub(r"^[\s_.,-]+|[\s_,-]+$", "", re.sub(r"\s*_\s*", ", ", name)).strip()
    name = " ".join(name.split())
    if cut:
        name = name.rsplit(" ", 1)[0].rstrip(" ,(-") + " …"
    if group and name and not name.startswith(group):
        name = f"{group}: {name}"
    return name or group or "সরকারি নথি"


def shown_title(doc_id, title="") -> str:
    key = _key(doc_id)
    if key in _names():
        return _names()[key]
    title = str(title or "").strip()
    if title and _key(title) != key:  # a real title from the metadata, for example "নাম (Policy, 2011-12-01 00:00:00)"
        return re.sub(r"\s*\([^()]*(?:-{2,}|00:00:00)[^()]*\)$", "", title)
    return tidy(key)
