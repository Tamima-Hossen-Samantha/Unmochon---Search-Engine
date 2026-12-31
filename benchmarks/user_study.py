"""User study: six questions, three answered with Unmochon and three with Google, then the ten SUS statements.

  python benchmarks/user_study.py --make 20     write the blank sheets (results/human/study_tasks.csv, study_sus.csv)
  python benchmarks/user_study.py               print the result

How to run it with people: docs/USER_STUDY.md. Tool and question set change places from one person to the next, and so does
the order, so an easy question or getting tired helps both tools equally. The sheets hold no names and no e-mails.
"""
from __future__ import annotations

import argparse
import math
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "benchmarks" / "dataset300"))
from show_results import frac, mcnemar, read_sheet, table, write_sheet  # noqa: E402

TOOLS = ("Unmochon", "Google")
DONE, SECONDS = "DONE (Y/N)", "SECONDS"
# The sets are alike: a limit in force now, the limit in the 2013 policy, a fact with its line in the official document.
TASKS = {
    "A1": ("বিধবা ভাতা পেতে আবেদনকারীর বছরে গড় আয় এখন সর্বোচ্চ কত টাকা হতে পারে?", "15,000 (2024 policy, page 5)"),
    "A2": ("২০১৩ সালের নীতিমালায় বয়স্ক ভাতার আবেদনকারীর বছরে গড় আয়ের সীমা কত টাকা ছিল?", "10,000 (2013 policy)"),
    "A3": ("ফ্যামিলি কার্ড পেলে একটি পরিবার মাসে কত টাকা পাবে? সরকারি নথিতে লাইনটি দেখান।", "2,500 (guideline 2026, page 6) + the line is on the screen"),
    "B1": ("বয়স্ক ভাতা পেতে আবেদনকারীর বছরে গড় আয় এখন সর্বোচ্চ কত টাকা হতে পারে?", "45,000 (Department of Social Services website)"),
    "B2": ("২০১৩ সালের নীতিমালায় বিধবা ভাতার আবেদনকারীর বছরে গড় আয়ের সীমা কত টাকা ছিল?", "12,000 (2013 policy)"),
    "B3": ("দগ্ধ ব্যক্তি পুনর্বাসন ঋণ নিলে কয়টি কিস্তিতে শোধ করতে হয়? সরকারি নথিতে লাইনটি দেখান।", "20 (policy 2025, page 13) + the line is on the screen"),
}


def plan(n: int) -> list[tuple[str, str]]:
    """The six (task, tool) of participant n, in order. Four kinds of people: which tool first, which set with it."""
    first, second = TOOLS if n % 2 else TOOLS[::-1]
    one, two = "AB" if (n - 1) % 4 < 2 else "BA"
    return [(one + str(i), first) for i in (1, 2, 3)] + [(two + str(i), second) for i in (1, 2, 3)]


def make(people: int, folder: Path):
    write_sheet(folder / "study_tasks.csv", [
        {"participant": f"P{n:02}", "tool": tool, "task": task, "question": TASKS[task][0], "correct_answer (do not show)": TASKS[task][1],
         DONE: "", SECONDS: ""} for n in range(1, people + 1) for task, tool in plan(n)])
    write_sheet(folder / "study_sus.csv", [
        {"participant": f"P{n:02}", **{f"S{i} (1-5)": "" for i in range(1, 11)}, "AGE GROUP": "", "NOTE": ""} for n in range(1, people + 1)])


def sus(answers: list[int]) -> float:
    """Brooke 1996: odd statements count answer - 1, even ones 5 - answer; the sum times 2.5 (0 to 100)."""
    return 2.5 * sum(a - 1 if i % 2 == 0 else 5 - a for i, a in enumerate(answers))


def interval(values: list[float]) -> str:
    """95% confidence interval of the mean (t distribution)."""
    from scipy.stats import t
    half = t.ppf(0.975, len(values) - 1) * statistics.stdev(values) / math.sqrt(len(values))
    return f"{statistics.mean(values) - half:.1f} to {statistics.mean(values) + half:.1f}"


def show(folder: Path):
    tasks = [r for r in read_sheet(folder / "study_tasks.csv") if r[DONE]]
    done = lambda r: r[DONE].upper().startswith("Y")
    rows, share = [], {}
    for tool in TOOLS:
        mine = [r for r in tasks if r["tool"] == tool]
        times = [float(r[SECONDS]) for r in mine if done(r) and r[SECONDS]]
        rows.append([tool, frac(sum(map(done, mine)), len(mine)), f"{statistics.median(times):.0f} s" if times else "-"])
        share[tool] = {p: sum(done(r) for r in mine if r["participant"] == p) for p in {r["participant"] for r in mine}}
    both = share[TOOLS[0]].keys() & share[TOOLS[1]].keys()
    table(f"USER STUDY 1. Tasks solved within 3 minutes ({len(both)} people, 3 tasks with each tool)",
          ["Tool", "Solved", "Median time of the solved ones"], rows)
    better, worse = (sum(share[a][p] > share[b][p] for p in both) for a, b in (TOOLS, TOOLS[::-1]))
    print(f"More tasks solved with Unmochon: {better} people, with Google: {worse}, the same: {len(both) - better - worse}"
          f" (exact sign test p = {mcnemar(better, worse):.4f})")
    scores = []
    for r in read_sheet(folder / "study_sus.csv"):
        answers = [r[f"S{i} (1-5)"] for i in range(1, 11)]
        if all(a in ("1", "2", "3", "4", "5") for a in answers):
            scores.append(sus([int(a) for a in answers]))
        elif any(answers):
            print(f"{r['participant']}: not counted, every statement needs a number from 1 to 5")
    if len(scores) > 1:
        table("USER STUDY 2. System Usability Scale, Unmochon (0 to 100; 68 is the usual average)", ["People", "Mean", "SD", "95% interval"],
              [[len(scores), f"{statistics.mean(scores):.1f}", f"{statistics.stdev(scores):.1f}", interval(scores)]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--make", type=int, default=0, metavar="PEOPLE", help="write blank sheets for this many people (12, 16, 20, ...)")
    ap.add_argument("--folder", type=Path, default=REPO / "results" / "human")
    a = ap.parse_args()
    make(a.make, a.folder) if a.make else show(a.folder)
