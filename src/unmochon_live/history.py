"""Rule history: which numbers of a policy changed from one edition to the next.

  python -m unmochon_live.history                    compare the editions, write the result and a sheet to check
  python -m unmochon_live.history --read --by NAME   read the Y / N answers of the sheet back

No AI is used. data/policy_editions.json says which documents are editions of the same policy. Two lines are the same
rule when their words, without the numbers, are nearly the same. The result (data/govkg/rule_history.json) is the
temporal part of GovKG: (policy, rule, number, date), each with the line of the document that says so.
The app shows only what a person has checked.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import unicodedata
from functools import lru_cache
from pathlib import Path

from .cancelled import ROOT, clean, index_clauses, one_line
from .titles import shown_title

EDITIONS = ROOT / "data" / "policy_editions.json"
HISTORY = ROOT / "data" / "govkg" / "rule_history.json"
SHEET = ROOT / "results" / "human" / "rule_changes_to_check.csv"
TEAM_PAIRS = ROOT / "data" / "benchmark" / "contradictions_seed.json"
SAME_RULE = 0.6  # chosen on Social Welfare only


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


# ------------------------------------------------------------------ numbers of a line
COUNT = nfc("শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগার বার তের চৌদ্দ পনের ষোল সতের আঠার উনিশ বিশ একুশ বাইশ তেইশ চব্বিশ "
            "পঁচিশ ছাব্বিশ সাতাশ আটাশ উনত্রিশ ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ উনচল্লিশ "
            "চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ উনপঞ্চাশ পঞ্চাশ একান্ন বায়ান্ন "
            "তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন উনষাট ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি "
            "আটষট্টি উনসত্তর সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর উনআশি আশি একাশি বিরাশি "
            "তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি উননব্বই নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই "
            "সাতানব্বই আটানব্বই নিরানব্বই").split()
TIMES = {"শত": 100, "হাজার": 1000, "লক্ষ": 10**5, "লাখ": 10**5, "কোটি": 10**7, "thousand": 1000, "lakh": 10**5, "crore": 10**7}


def _key(word: str) -> str:
    """The same key for the usual spellings of a number word: পঁচিশ/পচিশ, বার/বারো, চৌদ্দ/চোদ্দ."""
    word = nfc(word).replace("ঁ", "").replace("ী", "ি").replace("ূ", "ু").replace("ৌ", "ো").replace("়", "")
    return word.rstrip("ো") if len(word) > 2 else word


WORDS = {_key(w): i for i, w in enumerate(COUNT)} | {_key(w): v for w, v in {"একানব্ই": 91, "দেড়": 1.5, "আড়াই": 2.5}.items()}
UNITS = {"টাকা": "টাকা taka tk", "বছর": "বছর বৎসর years year", "মাস": "মাস months month", "সপ্তাহ": "সপ্তাহ weeks week",
         "দিন": "দিন days day", "কর্মদিবস": "কর্মদিবস কার্যদিবস", "ঘণ্টা": "ঘণ্টা ঘন্টা hours hour", "মিনিট": "মিনিট minutes",
         "জন": "জন persons members", "শতাংশ": "শতাংশ % ভাগ percent", "কেজি": "কেজি kg", "মেট্রিক টন": "মেঃটন মেট্রিকটন মেঃ_টন মে._টন মেট্রিক_টন mt",
         "একর": "একর acres acre", "শতক": "শতক", "হেক্টর": "হেক্টর", "ফুট": "ফুট feet", "মিটার": "মিটার meters metres",
         "কিলোমিটার": "কিলোমিটার কিঃমিঃ কি.মি. কি.মি km", "টি": "টি", "কপি": "কপি copies", "বস্তা": "বস্তা"}
UNIT_OF = {nfc(w.replace("_", " ")): unit for unit, ws in UNITS.items() for w in ws.split()}
_any = lambda words: "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
DIGITS = r"\d[\d,]*(?:\.\d+)?"
UNIT = rf"({_any(UNIT_OF)})" + nfc(r"(?:ের|র|য়|ে|তে|কে|ও)?(?![\u0980-\u09ffa-z])")
NUMBER = re.compile(rf"(?<![\d.,/-])(?:({DIGITS})\s*(?:-|–|হতে|থেকে|to)\s*)?({DIGITS})\s*(?:/[-=]*|=)?\s*(?:\(([^()]{{2,45}})\))?\s*"
                    rf"({_any(TIMES)})?\s*(?:\(([^()]{{2,45}})\))?\s*{UNIT}", re.I)
MONEY = re.compile(rf"(?:টাকা|টাঃ|৳|\btk\.?|\btaka)\s*[:ঃ]?\s*({DIGITS})\s*(?:/[-=]*)?\s*(?:\(([^()]{{2,45}})\))?\s*({_any(TIMES)})?", re.I)
SPOKEN = re.compile(rf"(?<![\u0980-\u09ff])([\u0980-\u09ff]+(?:\s+[\u0980-\u09ff]+){{0,4}}?)\s*{UNIT}")


def in_words(text: str):
    """'বার হাজার' -> 12000, 'একশত পঞ্চাশ' -> 150. None when a word is not a number."""
    total = part = 0
    found = re.findall(r"[a-z\u0980-\u09ff]+", re.sub(r"(শত|হাজার|লক্ষ|লাখ|কোটি)", r" \1 ", nfc(text).lower()))
    found = [w for w in found if w not in ("টাকা", "মাত্র")]
    if set(found) <= TIMES.keys():  # only "হাজার": the word before it could not be read
        return None
    for w in found:
        if _key(w) in WORDS:
            part += WORDS[_key(w)]
        elif w == "শত":
            part = (part or 1) * 100
        elif w in TIMES:
            total, part = total + (part or 1) * TIMES[w], 0
        else:
            return None
    return total + part if found else None


def _value(digits, spelled, times) -> tuple[float, bool | None]:
    """(value, misread). Bangla documents often write a number twice, 5,000 (পাঁচ হাজার): when the two differ, OCR has
    misread a digit (৪ looks like 8), so the words count. misread is None when there are no words to compare with."""
    value, factor = float(digits.replace(",", "") or 0), TIMES.get((times or "").lower(), 1)
    word = in_words(spelled) if spelled else None
    if word is None or word in (value, value * factor):
        return value * factor, None if word is None else False
    return word * (1 if re.search(_any(TIMES), spelled) else factor), True


def numbers(line: str) -> list[dict]:
    """Every number with a unit in a line (Bangla digits already changed to 0-9): value, unit, misread."""
    out, used = [], []
    add = lambda value, unit, misread=None: out.append({"value": value, "unit": unit, "misread": misread})
    for m in NUMBER.finditer(line):
        low, digits, before, times, after, unit = m.groups()
        value, misread = _value(digits, before or after, times)
        used.append(m.span())
        if low:
            add(float(low.replace(",", "")) * (value / (float(digits.replace(",", "")) or 1) if not misread else 1), UNIT_OF[unit.lower()])
        add(value, UNIT_OF[unit.lower()], misread)
    for m in MONEY.finditer(line):
        if not any(a < m.end(1) and m.start(1) < b for a, b in used) and ("," in m[1] or "/" in m[0] or m[3]):
            add(*(lambda v: (v[0], "টাকা", v[1]))(_value(m[1], m[2], m[3])))
    for m in SPOKEN.finditer(line):  # একটানা তিন মাস, একজন
        if any(a < m.end() and m.start() < b for a, b in used):
            continue
        said = m[1].split()
        while said and in_words(" ".join(said)) is None:
            said.pop(0)
        value = in_words(" ".join(said)) if said else None
        if value and (value, m[2]) != (1, "টি"):  # একটি means "a"
            add(value, UNIT_OF[m[2].lower()])
    return out


# ------------------------------------------------------------------ the same rule in two editions
CUT = re.compile(r"[।;|]|(?<=[a-z)])\.\s|(?<=\s)(?=\(?(?:[ক-হ]|\d{1,2})[).]\s)")


def grams(line: str) -> set:
    """The words of a line, without numbers and brackets, as a set of three letters each."""
    letters = re.sub(r"\([^()]{0,45}\)|[^\u0980-\u09ffa-z ]+", " ", line.lower())
    kept = " ".join(w for w in letters.split() if len(w) > 1)
    return {kept[i:i + 3] for i in range(len(kept) - 2)} if kept.count(" ") >= 2 else set()


def rule_lines(text: str) -> list[dict]:
    """The lines of a clause that hold a number: the quote, its numbers and its grams."""
    original, text, out, start = one_line(text), clean(text), [], 0
    for end, after in [m.span() for m in CUT.finditer(text)] + [(len(text), len(text))]:
        line, quote, start = text[start:end], original[start:end].strip(" ,.:-"), after
        found = numbers(line) if len(line) < 400 else []
        if found and grams(line):
            out.append({"line": quote, "numbers": found, "grams": grams(line)})
    return out


def alike(old: list[set], new: list[set]):
    """How alike two lines are, from 0 to 1 (Dice coefficient of the grams): a row for every new line, a column for every old one."""
    import numpy as np
    place = {g: i for i, g in enumerate(set().union(*old))}
    a, b = np.zeros((len(old), len(place)), np.float32), np.zeros((len(new), len(place)), np.float32)
    for table, lines in ((a, old), (b, new)):
        for row, line in zip(table, lines):
            row[[place[g] for g in line if g in place]] = 1
    size = lambda lines: np.array([len(g) for g in lines], np.float32)
    return 2 * (b @ a.T) / (size(new)[:, None] + size(old)[None, :])


def changed_units(old: dict, new: dict):
    """Units whose numbers are different. None when the two lines have no unit in common."""
    values = lambda step, unit: {n["value"] for n in step["numbers"] if n["unit"] == unit}
    both = {n["unit"] for n in old["numbers"]} & {n["unit"] for n in new["numbers"]}
    return sorted(u for u in both if values(old, u) != values(new, u)) if both else None


def follow(editions: list[list[dict]]) -> list[list[dict]]:
    """Follow every rule through the editions, oldest first. Two lines are the same rule when each is the other's best match."""
    rules: list = []
    for number, lines in enumerate(editions):
        lines = list({(x["line"], x["doc_id"]): {**x, "edition": number} for x in lines}.values())
        table = alike([r[-1]["grams"] for r in rules], [x["grams"] for x in lines]) if rules and lines else None
        new = []
        for j, x in enumerate(lines):
            i = int(table[j].argmax()) if table is not None else 0
            if table is not None and table[j, i] >= SAME_RULE and j == table[:, i].argmax() and changed_units(rules[i][-1], x) is not None:
                x.update(alike=round(float(table[j, i]), 2), changed=changed_units(rules[i][-1], x))
                rules[i].append(x)
            else:
                new.append([x])
        rules += new
    return [r for r in rules if len(r) > 1]


# ------------------------------------------------------------------ allowance tables of the official pages
TABLE_ROW = re.compile(r"((?:19|20)\d\d)-(?:20)?\d\d\s*\|?\s*(\d[\d,]*\.\d+)\s*\|?\s*(\d{2,4})(?:/-)?\s*\|?\s*(\d[\d,]*\.\d+)")


def yearly_rates(clauses: list[dict]) -> tuple[list[dict], list[dict]]:
    """Rows "year, people in thousands, taka a month, budget in crore". A row proves itself: people x taka x 12 = budget.
    Returns the rows that agree within 3 percent, and the rows that do not."""
    good, odd = {}, {}
    for c in clauses:
        for m in TABLE_ROW.finditer(clean(c["text"])):
            people, budget = float(m[2].replace(",", "")), float(m[4].replace(",", ""))
            row = {"year": int(m[1]), "people": people, "rate": int(m[3]), "budget": budget, **{k: c[k] for k in ("doc_id", "clause_id", "page", "ministry")}}
            fits = budget and abs(people * row["rate"] * 12 / 10**4 / budget - 1) <= 0.03
            (good if fits else odd).setdefault(row["year"], row)
    if len(good) < 4:  # not such a table
        return [], []
    return [good[y] for y in sorted(good)], [odd[y] for y in sorted(odd) if y not in good]


def steps_of(rates: list[dict]) -> list[dict]:
    """The years in which the amount changed."""
    return [r for i, r in enumerate(rates) if i == 0 or r["rate"] != rates[i - 1]["rate"]]


# ------------------------------------------------------------------ build
PRINTED = re.compile(nfc(r"(?<!\d)\d{1,2}(?:[/-]\d{1,2}[/-]|\s*(?:জানুয়ার|ফেব্রুয়ার|মার্চ|এপ্রিল|মে|জুন|জুলাই|আগ|সেপ্টে|অক্টো|নভে|ডিসে)"
                         r"[\u0980-\u09ff]*\s*,?\s*)((?:19|20)\d\d)(?!\d)"))


def printed_year(clauses: list[dict]) -> str:
    """The first full date on the first pages of a document, for editions without a year in the list."""
    dates = (PRINTED.search(clean(c["text"])) for c in clauses if c["page"] <= 6)
    return next((m[1] for m in dates if m), "?")


def build(clauses: list[dict], policies: list[dict]) -> list[dict]:
    documents: dict = {}
    for c in sorted(clauses, key=lambda c: (c["page"], c["clause_id"])):
        documents.setdefault(c["doc_id"], []).append(c)
    out = []
    for p in policies:
        editions, lines, everything = [], [], []
        for e in p["editions"]:
            mine = [c for d in e["docs"] for c in documents.get(d, [])]
            everything += mine
            editions.append({**e, "date": printed_year(mine) if e["date"] == "?" else e["date"], "title": shown_title(e["docs"][0]),
                             "missing": [d for d in e["docs"] if d not in documents],
                             "opening": " ".join(one_line(c["text"]) for c in mine[:3])[:200]})
            lines.append([{**x, **{k: c[k] for k in ("clause_id", "doc_id", "page", "ministry")}} for c in mine for x in rule_lines(c["text"])])
        rules = [{"steps": [{k: v for k, v in s.items() if k != "grams"} for s in steps]} for steps in follow(lines)]
        rates, odd = yearly_rates(everything)
        out.append({**p, "editions": editions, "lines": sum(map(len, lines)), "rules": rules, "rates": rates, "odd_rates": odd})
    return out


def in_numbers(step: dict, units) -> str:
    return ", ".join(f"{n['value']:,.10g} {n['unit']}" for n in step["numbers"] if n["unit"] in units)


def questions(policies: list[dict]) -> list[dict]:
    """The rows of the sheet: (year, number, text, file, page) of the old and the new line. `store` is where the answer is kept."""
    rows = []
    year = lambda e: e["date"][:4] or "website"
    for p in policies:
        side = lambda e: (year(e), "", f"{e['title']} | {e['opening']}", e["docs"][0], "")
        rows += [{"ask": "Is NEW a newer edition of the same policy?", "policy": p["policy"], "old": side(a), "new": side(b), "store": b}
                 for a, b in zip(p["editions"], p["editions"][1:])]
    for p in policies:
        for r in p["rules"]:
            for a, b in zip(r["steps"], r["steps"][1:]):
                side = lambda s: (year(p["editions"][s["edition"]]), in_numbers(s, b["changed"]), s["line"], s["doc_id"], s["page"])
                if b["changed"]:
                    rows.append({"ask": "Same rule, and both numbers right?", "policy": p["policy"], "old": side(a), "new": side(b), "store": b})
        if p["rates"]:
            last, steps = p["rates"][-1], steps_of(p["rates"])
            rows.append({"ask": "Are these monthly amounts right?", "policy": p["policy"], "old": ("",) * 5, "store": p,
                         "new": ("", ", ".join(f"{r['year']}: {r['rate']}" for r in steps), "yearly table of the page", last["doc_id"], last["page"])})
    return rows


# ------------------------------------------------------------------ used by the app
@lru_cache(maxsize=2)
def _checked(path: Path, stamp: float) -> list[dict]:
    out = []
    for p in json.loads(path.read_text(encoding="utf-8")):
        if any(e.get("answer") != "Y" for e in p["editions"][1:]):
            continue
        rules = []
        for r in p["rules"]:
            parts = [r["steps"][:1]]
            for s in r["steps"][1:]:
                if s["changed"] and s.get("answer") != "Y":  # nobody agreed with this change: do not join the two lines
                    parts.append([s])
                else:
                    parts[-1].append(s)
            rules += [[{**s, "grams": grams(clean(s["line"]))} for s in part] for part in parts if any(s["changed"] for s in part[1:])]
        out.append({**p, "rules": rules, "rates": p["rates"] if p.get("answer") == "Y" else [],
                    "edition_of": {d: k for k, e in enumerate(p["editions"]) for d in e["docs"]}})
    return out


def checked(path: Path | None = None) -> list[dict]:
    """The policies whose editions a person has checked, with the changes that a person has checked."""
    path = path or HISTORY
    return _checked(path, os.path.getmtime(path)) if path.exists() else []


BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
MONTHS = {"bn": "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর".split(),
          "en": "January February March April May June July August September October November December".split()}
KINDS = {"website": ("ওয়েবসাইট", "website"), "draft": ("খসড়া", "draft"), "amendment": ("সংশোধনী", "amendment")}
COMPARE = re.compile(nfc(r"পরিবর্তন|পার্থক্য|তফাত|তুলনা|বদল|আগের|পুরনো|পুরোনো|পুরাতন|সংস্করণ|chang|differ|compar|previous|earlier|version"), re.I)
AMOUNT = re.compile(nfc(r"টাকা|পরিমাণ|ভাতার হার|মাসিক হার|ভাতা কত|how much|amount|\brates?\b"), re.I)
INCOME = re.compile(nfc(r"আয়|\bincome"), re.I)
ENDING = re.compile(nfc(r"(?<=\S{3})(?:গুলোর|গুলো|দেরকে|দের|টির|টি|ের|তে|কে|র|ে|য়)$"))
COMMON = set(nfc("কত কী কি কোন কে কার কখন কীভাবে কিভাবে জন্য হতে হবে হয় ছিল আছে পেতে পারে করতে এবং আর থেকে মধ্যে অনুযায়ী সাল সালে সালের "
                 "নীতিমালা ভাতা the what how for and from with was were are does").split()) | UNIT_OF.keys()


def label(editions: list[dict], number: int) -> dict:
    """'২০২৪', or 'মে ২০২৫' when two editions are from the same year."""
    e = editions[number]
    year, month, kind = e["date"][:4], e["date"][5:7], KINDS.get(e.get("kind"))
    if year in ("", "?"):
        return dict(zip(("bn", "en"), kind or ("সাল জানা নেই", "year unknown")))
    twice = month and sum(x["date"][:4] == year for x in editions) > 1
    return {k: (f"{MONTHS[k][int(month) - 1]} " if twice else "") + (year.translate(BN_DIGITS) if k == "bn" else year)
               + (f" ({kind[k == 'en']})" if kind else "") for k in ("bn", "en")}


def _rule(p: dict, steps: list[dict], viewer, asked=()) -> list[dict]:
    """One changed rule for the page: the line and the number of every edition, side by side."""
    units, editions = {u for s in steps[1:] for u in s["changed"]}, p["editions"]
    before = [s["edition"] for s in steps if len(asked) == 1 and editions[s["edition"]]["date"][:4].isdigit() and int(editions[s["edition"]]["date"][:4]) <= asked[0]]
    return [{"when": label(editions, s["edition"]), "latest": s["edition"] == len(editions) - 1, "then": s["edition"] == max(before, default=-1),
             "values": [[n["value"], n["unit"]] for n in s["numbers"] if n["unit"] in units], "line": s["line"], "id": s["clause_id"], "page": s["page"],
             "viewer_url": viewer(s["clause_id"], s["doc_id"], s["ministry"], s["page"], s["line"])} for s in steps]


def _rates(p: dict, viewer, asked=()) -> dict | None:
    """The yearly amounts for the page, from the year of the question on."""
    if not p["rates"]:
        return None
    steps, last = steps_of(p["rates"]), p["rates"][-1]
    start = max((k for k, r in enumerate(steps) if asked and r["year"] <= asked[0]), default=0)
    return {"steps": [[r["year"], r["rate"]] for r in steps[start:]], "id": last["clause_id"], "page": last["page"],
            "viewer_url": viewer(last["clause_id"], last["doc_id"], last["ministry"], last["page"], "")}


def all_changes(viewer, path: Path | None = None) -> list[dict]:
    """Everything a person has checked, policy by policy, for the page /changes."""
    return [{"policy": {"bn": p["policy"], "en": p["en"]}, "editions": [label(p["editions"], k) for k in range(len(p["editions"]))],
             "rules": [_rule(p, steps, viewer) for steps in p["rules"]], "rates": _rates(p, viewer)} for p in checked(path) if p["rules"] or p["rates"]]


def _fit(text: str, terms: set) -> int:
    """How many of the words of the question are in the text."""
    text = clean(text).lower()
    return sum(t in text for t in terms)


def _box(p: dict, cards: dict, question: str, terms: set, asked: list, viewer, closest) -> tuple[int, dict]:
    """The changes of one policy, and the number of the result that shows them. cards: number -> result of this policy."""
    newest, edition = len(p["editions"]) - 1, {i: p["edition_of"][e.document_id] for i, e in cards.items()}
    compare = bool(COMPARE.search(question)) or len(asked) > 1
    subject = {t for t in terms if not _fit(p["policy"] + " " + p["en"], {t})}  # the name of the policy says nothing about the rule
    lines = {i: [x["grams"] for x in rule_lines(e.text)] for i, e in cards.items()}
    found = []  # (words in common with the question, result that holds the line of the rule, the rule)
    for steps in p["rules"]:
        line = {s["edition"]: s["grams"] for s in steps}
        holds = [i for i in cards if lines[i] and edition[i] in line and alike([line[edition[i]]], lines[i]).max() >= SAME_RULE]
        found.append((_fit(" ".join(s["line"] for s in steps), subject), holds, steps))
    found.sort(key=lambda f: -f[0])
    held = [f for f in found if f[0] and f[1]]
    rates = _rates(p, viewer, asked) if AMOUNT.search(question) and not INCOME.search(question) else None
    if compare:
        shown = [f for f in found if f[0]][:3] or ([] if rates else found[:3])
    else:
        shown = [f for f in held or found if f[0] and f[0] == (held or found)[0][0]]
    # the same question asked to the editions that are not among the results; a rule that is shown has its newest line already
    told = {p["edition_of"].get(((e.cancelled or {}).get("now") or {}).get("doc_id")) for e in cards.values()} | set(edition.values())
    absent = [k for k in range(newest, -1, -1) if k not in told and (compare or k == newest and not held)]
    answers = [(k, closest(p["editions"][k]["docs"][0])) for k in absent[:2]]
    return held[0][1][0] if held else min(cards), {
        "policy": {"bn": p["policy"], "en": p["en"]}, "same_rule": bool(held) and not compare, "asked": asked[0] if len(asked) == 1 else None,
        "shown": [_rule(p, f[2], viewer, asked) for f in shown], "more": [_rule(p, f[2], viewer, asked) for f in found if not any(f is x for x in shown)],
        "rates": rates, "others": [{"when": label(p["editions"], k), **c, "viewer_url": viewer(c["id"], c["doc_id"], c["ministry"], c["page"], c["text"])}
                                   for k, c in answers if c]}


def attach(evidence: list, question: str, viewer, closest, path: Path | None = None) -> list:
    """Adds `history` to the stored clauses of a policy that we have in more than one edition; the order stays the same.
    viewer(clause_id, doc_id, ministry, page, text) -> PDF viewer link. closest(doc_id) -> the clause of that document that
    answers the question, or None when the reranker is not sure."""
    question = clean(question)
    terms = {ENDING.sub("", w) for w in re.findall(r"[a-z\u0980-\u09ff]{3,}", question.lower()) if w not in COMMON} - COMMON
    named = lambda p: _fit(p["policy"] + " " + p["en"], terms)
    out, groups = list(evidence), {}
    for i, e in enumerate(evidence):
        mine = [p for p in checked(path) if e.source_kind == "corpus_clause" and e.document_id in p["edition_of"]]
        if len(mine) > 1:  # one document can be the newest edition of several policies: the question decides
            mine = sorted(filter(named, mine), key=named, reverse=True)
        if mine:
            p, newest = mine[0], len(mine[0]["editions"]) - 1
            groups.setdefault(p["policy"], (p, {}))[1][i] = e
            k = p["edition_of"][e.document_id]
            out[i] = e.model_copy(update={"history": {"when": label(p["editions"], k), "newer": label(p["editions"], newest) if k < newest else None}})
    if groups:  # one box, for the policy that fits the question best
        p, cards = max(groups.values(), key=lambda g: named(g[0]))
        asked = sorted({int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", question)})
        i, box = _box(p, cards, question, terms, asked, viewer, closest)
        out[i] = out[i].model_copy(update={"history": out[i].history | box})
    return out


# ------------------------------------------------------------------ command line
def team_value(text: str):
    """The first number of a value that the team wrote by hand: '≤10,000 tk', '27.22 lakh', 'Three dealers ...'."""
    m = re.search(rf"({DIGITS})\s*(lakh)?", text)
    if m:
        return float(m[1].replace(",", "")) * (10**5 if m[2] else 1)
    return {"one": 1, "two": 2, "three": 3}.get(text.split()[0].lower())


def team_pairs_found(policies: list[dict]) -> dict:
    """Pair id -> True when this method found, by itself, the old and the new number that the team had written by hand."""
    pairs = {x["pair_id"]: x for x in json.loads(TEAM_PAIRS.read_text(encoding="utf-8"))["pairs"]}
    out = {}
    for p in policies:
        chains = [[[n["value"] for n in s["numbers"]] for s in r["steps"]] for r in p["rules"]]
        chains += [[[r["rate"]] for r in p["rates"]], [[r["people"] * 1000] for r in p["rates"]]]
        for pair in p.get("team_pairs", []):
            has = lambda values, side: any(abs(v - team_value(pairs[pair][side])) <= 0.01 * v for v in values)
            out[pair] = any(has(a, "older_value") and has(b, "newer_value") for c in chains for i, a in enumerate(c) for b in c[i + 1:])
    return out


def written_twice(clauses: list[dict]) -> dict:
    """Ministry -> [digits and words agree, they differ], for every number written both ways, such as ৫,০০০ (পাঁচ হাজার)."""
    out: dict = {}
    for c in clauses:
        for m in NUMBER.finditer(clean(c["text"])):
            misread = _value(m[2], m[3] or m[5], m[4])[1]
            if misread is not None:
                out.setdefault(c["ministry"], [0, 0])[misread] += 1
    return out


def filled() -> dict:
    """Row number -> Y or N. Excel may save the sheet with other separators or lose the Bangla letters, so nothing else is read."""
    lines = SHEET.read_bytes().decode("utf-8-sig", errors="replace").splitlines() if SHEET.exists() else []
    table = list(csv.reader(lines, delimiter=max(",;\t", key=lines[0].count))) if lines else []
    return {r[0].strip(): r[1].strip().upper()[:1] for r in table[1:] if len(r) > 1 and r[1].strip().upper()[:1] in ("Y", "N")}


def scan():
    started = time.time()
    last = questions(json.loads(HISTORY.read_text(encoding="utf-8"))) if HISTORY.exists() else []
    if any(last[int(i) - 1]["store"].get("answer") != a for i, a in filled().items() if i.isdigit() and 0 < int(i) <= len(last)):
        raise SystemExit("The sheet has answers that were not read yet, a new sheet would delete them. First run:\n"
                         "python -m unmochon_live.history --read --by NAME")
    clauses = index_clauses()
    policies = build(clauses, json.loads(EDITIONS.read_text(encoding="utf-8")))
    key = lambda r: (r["ask"], r["policy"], r["old"], r["new"])
    before = {key(r): r["store"] for r in last}
    for r in questions(policies):  # keep the answers of the last check
        r["store"].update({k: v for k, v in before.get(key(r), {}).items() if k in ("answer", "checked_by")})
    steps = [s for p in policies for r in p["rules"] for s in r["steps"]]
    later = [s for s in steps if "changed" in s]
    print(f"{len(policies)} policies, {sum(len(p['editions']) for p in policies)} editions, {sum(p['lines'] for p in policies)} lines with a number")
    print(f"Same rule found in the next edition: {len(later)} | number changed: {sum(bool(s['changed']) for s in later)} | not changed: {sum(not s['changed'] for s in later)}")
    print(f"Facts with a date (rule, number, date): {sum(len(s['numbers']) for s in steps) + sum(len(p['rates']) for p in policies)}")
    found = team_pairs_found(policies)
    print(f"Changes that the team wrote by hand: {sum(found.values())} of {len(found)} found. Not found: {[k for k, v in found.items() if not v]}")
    for ministry, (same, differ) in sorted(written_twice(clauses).items()):
        print(f"{ministry}: {same + differ} numbers written in digits and in words, {differ} differ (the words are used)")
    print("Not in the index:", [d for p in policies for e in p["editions"] for d in e["missing"]])
    HISTORY.write_text(json.dumps(policies, ensure_ascii=False, indent=1), encoding="utf-8")
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    with open(SHEET, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["No", "Y or N", "Question", "Policy", *(f"{a} {b}" for a in ("OLD", "NEW") for b in ("year", "number", "text", "file", "page"))])
        w.writerows([i, r["store"].get("answer", ""), r["ask"], r["policy"], *r["old"], *r["new"]] for i, r in enumerate(questions(policies), 1))
    print(f"{time.time() - started:.0f} seconds. Open this file in Excel and write Y or N in the second column:\n{SHEET}")


def read(name: str):
    answers, policies, total = filled(), json.loads(HISTORY.read_text(encoding="utf-8")), {}
    for i, r in enumerate(questions(policies), 1):
        if str(i) in answers:
            r["store"].update(answer=answers[str(i)], checked_by=name)
        group = total.setdefault((r["ask"], r["store"].get("ministry", "")), {"Y": 0, "N": 0, "": 0})
        group[r["store"].get("answer", "")] += 1
    HISTORY.write_text(json.dumps(policies, ensure_ascii=False, indent=1), encoding="utf-8")
    for (ask, ministry), n in total.items():
        print(f"{ask} {ministry:<20} Y {n['Y']} | N {n['N']} | empty {n['']}")


def main():
    p = argparse.ArgumentParser(description="Which numbers of a policy changed from one edition to the next")
    p.add_argument("--read", action="store_true", help="read the Y / N answers of the sheet")
    p.add_argument("--by", default="", help="name of the person who checked the sheet")
    a = p.parse_args()
    if a.read and not a.by.strip():
        raise SystemExit("Add your name: --by NAME")
    read(a.by.strip()) if a.read else scan()


if __name__ == "__main__":
    main()
