import json
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "benchmarks"), str(Path(__file__).resolve().parents[1] / "benchmarks" / "dataset300")]
import show_results
import user_study as study


def test_every_person_gets_each_question_once_and_the_tools_change_places():
    people = [study.plan(n) for n in range(1, 13)]
    assert all(sorted(task for task, _ in p) == sorted(study.TASKS) for p in people)
    assert set(Counter(row for p in people for row in p).values()) == {6}  # every question 6 times with each tool
    assert Counter(p[0] for p in people) == {("A1", "Unmochon"): 3, ("A1", "Google"): 3, ("B1", "Unmochon"): 3, ("B1", "Google"): 3}


def test_sus_score():
    assert study.sus([3] * 10) == 50 and study.sus([5, 1] * 5) == 100 and study.sus([1, 5] * 5) == 0
    assert study.sus([5, 4, 2, 1, 2, 3, 2, 4, 5, 2]) == 55


def test_result_of_filled_sheets(tmp_path, capsys):
    study.make(4, tmp_path)
    fill = lambda name, change: (tmp_path / name).write_text(change((tmp_path / name).read_text(encoding="utf-8-sig")), encoding="utf-8")
    lines = lambda text: [x for x in text.splitlines() if x]
    # made-up answers: everything solved with Unmochon in 40 s, nothing with Google
    fill("study_tasks.csv", lambda t: "\n".join(x if x.startswith("participant") else x[:-1] + ("Y,40" if ",Unmochon," in x else "n,180") for x in lines(t)))
    fill("study_sus.csv", lambda t: "\n".join(x if x.startswith("participant") else x[:3] + (",4,2" * 5 if x[:3] != "P04" else ",9" * 10) + ",," for x in lines(t)))
    study.show(tmp_path)
    out = capsys.readouterr().out
    assert "100.0% (12/12)" in out and "0.0% (0/12)" in out and "40 s" in out
    assert "with Unmochon: 4 people, with Google: 0, the same: 0" in out and "p = 0.1250" in out
    assert "P04: not counted" in out and "75.0" in out


def test_agreement_of_two_people(tmp_path, capsys):
    head = "id,OK (Y/N),NOTE\n"
    (tmp_path / "a.csv").write_text(head + "1,Y,\n2,Y,\n3,N,\n4,N,\n5,,\n", encoding="utf-8")
    (tmp_path / "b.csv").write_text(head + "1,y,x\n2,N,\n3,N,\n4,N,\n5,Y,\n", encoding="utf-8")
    show_results.agreement(tmp_path / "a.csv", tmp_path / "b.csv")
    out = capsys.readouterr().out
    assert "75.0% (3/4)" in out and "0.5" in out  # by hand: (0.75 - 0.5) / (1 - 0.5)


def test_example_questions_give_nothing_away():
    """The home page shows only practice questions that the app answered with the right clause first; no held-out one, none of the study."""
    root = Path(__file__).resolve().parents[1]
    read = lambda f: [json.loads(line) for line in (root / f).read_text(encoding="utf-8").splitlines() if line.strip()]
    ours = json.loads((root / "src/unmochon_live/ui/static/questions.json").read_text(encoding="utf-8"))
    drafts = {q["query_id"]: q for m in ("SW", "AG", "DM") for q in read(f"data/dataset300/questions_draft_{m}.jsonl")}
    first = {r["query_id"]: r["ranked_ids"][0] for r in read("results/poster_eval_v5/predictions_hybrid_reranker.jsonl") if r["ranked_ids"]}
    held_out = {q["question"] for q in drafts.values() if q["split"] == "heldout"}
    assert len({q["bn"] for q in ours}) == len(ours) and all(q["bn"] and q["en"] for q in ours)
    assert not {q["bn"] for q in ours} & (held_out | {question for question, _ in study.TASKS.values()})
    for q in ours:
        if draft := drafts.get(q["id"]):
            assert draft["split"] == "dev" and draft["question"] == q["bn"] and first[q["id"]] == draft["source_clause_id"]
