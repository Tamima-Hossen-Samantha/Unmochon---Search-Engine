"""Repairs typed questions with the words of the documents themselves; no AI model.

  Banglish     "bidhoba vata"  -> "বিধবা ভাতা"   every word is matched by its sound
  misspelled   "সরবচ্চ"        -> "সর্বোচ্চ"      only a word that is rare in the documents, and only if a
                                                much more common word sounds the same
  did you mean "অপরাধীকার"     -> "অগ্রাধিকার"    a word that the documents do not know, and one letter further away; the
                                                reader decides (suggest)
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import re
from difflib import SequenceMatcher
from pathlib import Path

# common small words, which sound alike too often to be guessed
WORDS = dict(zip(
    """ami amar amake amra amader apni apnar tumi tar tara se she eta ota ei oi ki kivabe kibhabe kemne kemon kothay
    kokhon kobe keno koto kotodin kara kar kader ke kon koyta koiti ar o ba na ni theke jonno jonne sathe pore age
    er te re korbo korte kori kora korar kore korle korlam korche pabo pete pai pay pele paoya paowa pawa painai
    jabe jay jai jete hobe hoy hoi hole hoyeche ache achhe nai nei lagbe lage dite dibo deya dewa dey dile nite nile
    neya newa chele meye baba ma bari taka mash mas bochor bosor din boyos mara gele geche gese hisebe hishebe
    ferot dealer dilar vua bhua kaj free sob shob ekta ek dui tin char pach
    rabi robi prodona pronodona khatian namjari khajna dolil porcha pic picture change hariye""".split(),
    """আমি আমার আমাকে আমরা আমাদের আপনি আপনার তুমি তার তারা সে সে এটা ওটা এই ওই কি কীভাবে কীভাবে কীভাবে কেমন কোথায়
    কখন কবে কেন কত কতদিন কারা কার কাদের কে কোন কয়টি কয়টি আর ও বা না নি থেকে জন্য জন্য সাথে পরে আগে
    এর তে রে করব করতে করি করা করার করে করলে করলাম করছে পাব পেতে পাই পায় পেলে পাওয়া পাওয়া পাওয়া পাইনি
    যাবে যায় যাই যেতে হবে হয় হই হলে হয়েছে আছে আছে নেই নেই লাগবে লাগে দিতে দেব দেওয়া দেওয়া দেয় দিলে নিতে নিলে
    নেওয়া নেওয়া ছেলে মেয়ে বাবা মা বাড়ি টাকা মাস মাস বছর বছর দিন বয়স মারা গেলে গেছে গেছে হিসেবে হিসেবে
    ফেরত ডিলার ডিলার ভুয়া ভুয়া কাজ বিনামূল্যে সব সব একটা এক দুই তিন চার পাঁচ
    রবি রবি প্রণোদনা প্রণোদনা খতিয়ান নামজারি খাজনা দলিল পর্চা ছবি ছবি পরিবর্তন হারিয়ে""".split(), strict=True))
LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", "এ বি সি ডি ই এফ জি এইচ আই জে কে এল এম এন ও পি কিউ আর এস টি "
                   "ইউ ভি ডাব্লিউ এক্স ওয়াই জেড".split(), strict=True))
CONSONANTS = {**dict.fromkeys("কখ", "k"), **dict.fromkeys("গঘ", "g"), **dict.fromkeys("চছশষস", "s"),
              **dict.fromkeys("জঝয", "j"), **dict.fromkeys("টঠতথৎ", "t"), **dict.fromkeys("ডঢদধ", "d"),
              **dict.fromkeys("ঙঞণনং", "n"), **dict.fromkeys("পফ", "p"), **dict.fromkeys("বভ", "b"),
              **dict.fromkeys("র\u09dc\u09dd", "r"), "ম": "m", "ল": "l", "হ": "h", "\u09df": "y"}
VOWELS = {"া": "a", "ি": "i", "ী": "i", "ু": "u", "ূ": "u", "ৃ": "ri", "ে": "e", "ৈ": "oi", "ো": "o", "ৌ": "ou",
          "অ": "o", "আ": "a", "ই": "i", "ঈ": "i", "উ": "u", "ঊ": "u", "ঋ": "ri", "এ": "e", "ঐ": "oi", "ও": "o", "ঔ": "ou"}
DECOMPOSED = {"য\u09bc": "\u09df", "ড\u09bc": "\u09dc", "ঢ\u09bc": "\u09dd", "\u09c7\u09be": "\u09cb"}


def roman(word: str) -> str:
    """How a Bangla or Banglish word sounds, in plain Latin letters."""
    if word.isascii():
        w = re.sub(r"c(?=[eiyh])", "s", word.lower())
        w = w.replace("ng", "n").replace("x", "ks").translate(str.maketrans("cqfvwz", "kkpboj"))
        return re.sub(r"(.)\1+", r"\1", re.sub(r"(?<=[a-z])h", "", w))
    w = re.sub("[\u200c\u200dঁঃ]", "", word)
    for a, b in DECOMPOSED.items():
        w = w.replace(a, b)
    w = re.sub("্য|(?<=[সদতশজ])্ব", "", w.replace("ক্ষ", "খ").replace("জ্ঞ", "গ"))
    out = ""
    for i, ch in enumerate(w):
        out += CONSONANTS.get(ch) or VOWELS.get(ch, "")
        if ch in CONSONANTS and ch not in "ংৎ" and i + 1 < len(w) and w[i + 1] in CONSONANTS:
            out += "o"  # the vowel that is spoken but not written
    return re.sub(r"(.)\1+", r"\1", out)


def skeleton(word: str) -> str:
    """The consonants only: spelling mistakes are mostly in vowels, joined letters and similar consonants."""
    return re.sub(r"(.)\1+", r"\1", re.sub("[aeiouyh]", "", roman(word)))


def composed(word: str) -> str:
    for a, b in DECOMPOSED.items():
        word = word.replace(a, b)
    return word


def everyday() -> list[list[str]]:
    """Common Bangla and English words, most common first, from wordfreq 3 by Robyn Speer (data: CC BY-SA 4.0)."""
    return [line.split() for line in gzip.decompress((Path(__file__).parent / "everyday_words.txt.gz").read_bytes()).decode().split("\n")]


def plain(word: str) -> str:
    """The letters that are written, similar ones as one: two words that differ in one of these are one mistake apart."""
    if word.isascii():
        return word.lower()
    return "".join(CONSONANTS.get(ch) or VOWELS.get(ch, "") for ch in word)


def pieces(key: str) -> set[str]:
    """The key and the key without one of its letters: words that are one mistake apart have a piece in common."""
    return {key, *(key[:i] + key[i + 1:] for i in range(len(key)))}


def mistakes(a: str, b: str) -> int:
    """Letters to change, add, leave out or swap to make b of a."""
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, last, row = row, before, [i]
        for j, y in enumerate(b, 1):
            row.append(min(before[j] + 1, row[-1] + 1, before[j - 1] + (x != y)))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                row[-1] = min(row[-1], last[j - 2] + 1)
    return row[-1]


# To be suggested, a word must be this common; if it sounds exactly the same, this common; and this many times more than the next one
USUAL, SAME_SOUND, CLEARLY = 20, 2, 3
ENDINGS = "গুলোর গুলো গুলি দের টির টার ের কে তে টি টা রা \u09df র ে ও ই s ed ing".split()


class Speller:
    def __init__(self, counts: dict[str, int]):
        """counts: in how many clauses each word occurs."""
        self.counts = {w: n for w, n in counts.items() if re.fullmatch("[\u0980-\u09e3\u200c\u200d]+", w)}
        self.by_sound = collections.defaultdict(list)
        for w, n in self.counts.items():
            if n >= 3:  # rarer words are mostly scanning errors
                self.by_sound[skeleton(w)].append(w)
        # for suggest: how common a word is, in the documents and in daily life
        self.common = collections.Counter({composed(w): 4 * n for w, n in counts.items() if n > 1 and re.fullmatch("[\u0980-\u09e3\u200c\u200d]+|[a-z]+", w)})
        for language in everyday():
            for i, w in enumerate(language):
                self.common[composed(w)] += 100_000 // (i + 100)
        for question in json.loads((Path(__file__).parent / "ui/static/questions.json").read_text(encoding="utf-8")):
            for w in re.findall("[\u0980-\u09e3\u200c\u200d]+|[a-z]+", f"{question['bn']} {question['en']}".lower()):
                self.common[composed(w)] += USUAL  # passport, birth certificate
        self.by_piece = collections.defaultdict(list)
        for w, n in self.common.items():
            if n >= SAME_SOUND and len(w) > 3:
                for piece in pieces(plain(w)) if n >= USUAL else {plain(w)}:
                    self.by_piece[piece].append(w)

    @classmethod
    def from_bm25(cls, bm25):
        n = bm25.corpus_size
        return cls({w: round((n + 1) / (1 + math.exp(idf)) - 0.5) for w, idf in bm25.idf.items()})

    def suggest(self, text: str) -> str | None:
        """The question with its unknown words replaced by near ones, for "did you mean"; None if there is nothing to ask."""
        def word(m):
            w = m.group()
            return w if self.knows(w) else self.near(w) or w
        new = re.sub("[\u0980-\u09e3\u200c\u200d]+|[A-Za-z]+", word, text)
        return new if new != text else None

    def knows(self, w: str) -> bool:
        w = composed(w.lower())
        return len(plain(w)) < 4 or any(self.common.get(x, 0) for x in (w, *(w[:-len(e)] for e in ENDINGS if w.endswith(e))))

    def near(self, w: str) -> str | None:
        """The nearest common word that begins alike: one mistake apart, two in a long word. None if two words are as likely."""
        key = plain(composed(w))
        found = {x for piece in pieces(key) for x in self.by_piece.get(piece, ())}
        far = sorted((mistakes(key, plain(x)), -self.common[x], x) for x in found if x.isascii() == w.isascii() and plain(x)[0] == key[0])
        far = [f for f in far if f[0] <= (1 if len(key) < 9 else 2) and (f[0] == 0 or -f[1] >= USUAL)]
        if w.isascii() and len(w) == 4:  # so short: only a letter left out ("aply"), "jute" is not "June"
            far = [f for f in far if len(f[2]) > 4]
        if not far or len(far) > 1 and far[1][0] == far[0][0] > 0 and far[0][1] > CLEARLY * far[1][1]:
            return None
        return far[0][2]

    def written(self, word: str) -> str:
        """The same word with its dotted letters stored the way the documents store them (BM25 needs the same codes)."""
        one = word
        for a, b in DECOMPOSED.items():
            one = one.replace(a, b)
        two = one
        for a, b in DECOMPOSED.items():
            two = two.replace(b, a)
        return max(one, two, key=lambda w: self.counts.get(w, 0))

    def closest(self, word: str, minimum: float, at_least: int = 0) -> str | None:
        """The word of the documents that sounds most like this one; common words win near-ties."""
        sound, best = roman(word), (minimum, None)
        for w in self.by_sound.get(skeleton(word), ()):
            like = SequenceMatcher(None, sound, roman(w), autojunk=False).ratio()
            if self.counts[w] >= at_least and like >= minimum:
                best = max(best, (like + 0.03 * math.log10(self.counts[w]), w), key=lambda x: x[0])
        return best[1]

    def banglish(self, text: str) -> str:
        def word(m):
            w = m.group()
            low = w.lower()
            if low in WORDS and not (w.isupper() and len(w) > 1):
                return self.written(WORDS[low])
            if len(w) > 1 and (w.isupper() or not re.search("[aeiouy]", low)):  # NID, TCB
                return "".join(LETTERS[c] for c in low)
            return self.closest(w, 0.7) or w
        return re.sub("[A-Za-z]+", word, text)

    def bangla(self, text: str) -> str:
        def word(m):
            w = m.group()
            if len(skeleton(w)) < 2 or w in WORDS.values():
                return w
            new = self.closest(w, 0.75, at_least=20 * self.counts.get(self.written(w), 0))
            # only another ending (নীতিতে / নীতি) is not a spelling mistake
            return new if new and not w.startswith(new) and not new.startswith(w) else w
        return re.sub("[\u0980-\u09e3\u200c\u200d]+", word, text)
