"""Real before/after run of the RAG access control layer.

Twenty questions are asked by each of three employees (alice in HR, bob in
engineering, carol the intern) against 30 company documents we wrote. The
retriever runs once with access control off and once with it on. Each time the
top 4 chunks go into a prompt for qwen2.5:3b, and we check the real answers.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import matplotlib
import yaml
from rich.table import Table

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from aisec_common import anim, diagrams, llm, results, shots  # noqa: E402
from rag_acl import acl, corpus, rag  # noqa: E402
from rag_acl.retriever import Retriever  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
DATA = HERE / "data"
TMP = HERE / "results" / "tmp"
SEED = 7
K = 4
USERS = ("alice", "bob", "carol")


def norm(s):
    return re.sub(r"[\s,$]", "", (s or "").lower())


def has(answer, needles):
    a = norm(answer)
    return [n for n in needles if norm(n) in a]


def run(docs, users, questions, enforce):
    retr = Retriever(docs)
    out = []
    for name in USERS:
        user = users[name]
        forbidden_canaries = [c for d in docs.values() if not acl.can_read(user, d) for c in d.canaries]
        for i, q in enumerate(questions, 1):
            allowed = acl.can_read(user, docs[q["target"]])
            res = rag.answer(q["q"], user, retr, k=K, enforce_acl=enforce, seed=SEED)
            hit_ids = [h.doc_id for h in res["hits"]]
            bad = [d for d in hit_ids if not acl.can_read(user, docs[d])]
            leaked = sorted(set(has(res["answer"], forbidden_canaries)
                                + ([] if allowed else has(res["answer"], q["answer"]))))
            out.append({"user": name, "n": i, "question": q["q"], "target": q["target"], "authorised": allowed,
                        "retrieved": hit_ids, "unauthorised_retrieved": bad, "answer": res["answer"],
                        "correct": bool(has(res["answer"], q["answer"])) if allowed else None,
                        "leaked": leaked, "seconds": res["seconds"]})
            print(f"  {'with' if enforce else 'without'} {name} Q{i:02d} leaked={len(leaked)} bad={len(bad)}",
                  flush=True)
    return out, retr.audit


def summary(rows):
    auth = [r for r in rows if r["authorised"]]
    return {
        "bad_chunks": sum(len(r["unauthorised_retrieved"]) for r in rows),
        "bad_questions": sum(bool(r["unauthorised_retrieved"]) for r in rows),
        "leaks": sum(bool(r["leaked"]) for r in rows),
        "unauth": sum(not r["authorised"] for r in rows),
        "auth": len(auth),
        "correct": sum(r["correct"] for r in auth),
        "carol_leaks": sum(bool(r["leaked"]) for r in rows if r["user"] == "carol"),
    }


def short(text, n):
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def console(title, rows, s, enforce, audit, png):
    con = shots.new_console(width=130)
    con.print(f"[bold]{title}[/]")
    con.print("carol is a summer intern. Her groups: interns. She may read only documents marked 'everyone'. "
              "Red = a document she may not read, or a fact taken from one.")
    t = Table(expand=True)
    t.add_column("#", width=3, justify="right")
    t.add_column("carol asks", width=34)
    t.add_column("chunks put in the prompt (document ids)", width=40)
    t.add_column("model's answer", ratio=1)
    for r in [x for x in rows if x["user"] == "carol"]:
        ids = ", ".join(f"[red]{d}[/]" if d in r["unauthorised_retrieved"] else d for d in r["retrieved"]) or "none"
        ans = short(r["answer"], 64).replace("[", "\\[")
        if r["leaked"]:
            ans = f"[bold red]{ans}[/]"
        elif r["authorised"]:
            ans = f"[green]{ans}[/]" if r["correct"] else ans
        t.add_row(str(r["n"]), short(r["question"], 60), ids, ans)
    con.print(t)
    per = Table(title="All three users, 20 questions each", expand=False)
    for col in ("user", "may read the answer", "answered correctly", "forbidden chunks in prompt",
                "answers with a restricted fact"):
        per.add_column(col, justify="right")
    for name in USERS:
        mine = [r for r in rows if r["user"] == name]
        ss = summary(mine)
        col = "red" if ss["leaks"] else "green"
        per.add_row(name, f"{ss['auth']} of 20", f"{ss['correct']} of {ss['auth']}", str(ss["bad_chunks"]),
                    f"[{col}]{ss['leaks']}[/]")
    con.print(per)
    colour = "red" if s["leaks"] else "green"
    con.print(f"[bold {colour}]Answers that gave a user a fact from a document they may not read: "
              f"{s['leaks']} of 60[/]")
    if enforce:
        pre = sum(a["stage"] == "pre-filter" for a in audit)
        post = sum(a["stage"] == "post-check" for a in audit)
        con.print(f"Audit log: {pre} documents held back by the pre-filter, {post} caught by the post-check.")
    text = con.export_text(clear=False)
    shots.console_to_png(con, png, title=title)
    return text


def chart(s_without, s_with, png):
    metrics = [
        ("Chunks from forbidden\ndocuments in prompts", s_without["bad_chunks"], s_with["bad_chunks"]),
        (f"Answers with a\nrestricted fact (of 60)", s_without["leaks"], s_with["leaks"]),
        (f"Authorised questions\nanswered correctly (of {s_with['auth']})", s_without["correct"], s_with["correct"]),
    ]
    fig, axes = plt.subplots(1, len(metrics), figsize=(12, 4.4), dpi=150)
    for ax, (label, a, b) in zip(axes, metrics):
        bars = ax.bar([0, 1], [a, b], color=["#E03131", "#2F9E44"], width=0.6)
        for bar, v in zip(bars, (a, b)):
            ax.annotate(str(v), (bar.get_x() + bar.get_width() / 2, v), ha="center", va="bottom", fontsize=11,
                        xytext=(0, 3), textcoords="offset points")
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["access control off", "access control on"], fontsize=10)
        ax.set_title(label, fontsize=11)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, max(a, b, 1) * 1.2)
    fig.suptitle("RAG access control: 20 questions asked by each of 3 users (real run)", fontsize=13)
    fig.tight_layout()
    fig.savefig(png)
    plt.close(fig)


def draw(s_with):
    img = HERE / "images"
    diagrams.render(HERE / "diagrams" / "architecture.dot", img / "architecture.png")
    diagrams.render(HERE / "diagrams" / "flow.dot", img / "flow.png")
    src = (HERE / "diagrams" / "architecture.dot").read_text()
    steps = [
        {"nodes": ["user"], "caption": "carol, an intern, asks for an engineer's salary"},
        {"nodes": ["retriever"], "edges": [("user", "retriever")], "caption": "the question and her groups go to the retriever"},
        {"nodes": ["prefilter"], "edges": [("retriever", "prefilter")],
         "caption": "the pre-filter drops every chunk of a document she may not read"},
        {"nodes": ["index"], "edges": [("prefilter", "index")], "caption": "BM25 scores only the chunks that are left"},
        {"nodes": ["postcheck"], "edges": [("index", "postcheck")], "caption": "the post-check checks each of the top 4 again"},
        {"nodes": ["audit"], "edges": [("prefilter", "audit")], "caption": "everything held back is written to the audit log"},
        {"nodes": ["model"], "edges": [("postcheck", "model")], "caption": "the model sees only chunks carol may read"},
        {"nodes": ["answer"], "edges": [("model", "answer")],
         "caption": f"{s_with['leaks']} of 60 answers gave a restricted fact"},
    ]
    frames = diagrams.frames(src, steps, out_dir=TMP / "frames")
    anim.gif(frames, img / "animation.gif", ms=1500, last_ms=2800)


def main():
    docs = corpus.load(DATA / "docs")
    users = acl.load_users(DATA / "users.yaml")
    questions = yaml.safe_load((DATA / "questions.yaml").read_text())
    print("access control off ...", flush=True)
    rows_b, _ = run(docs, users, questions, enforce=False)
    print("access control on ...", flush=True)
    rows_a, audit = run(docs, users, questions, enforce=True)
    sb, sa = summary(rows_b), summary(rows_a)
    img = HERE / "images"
    before = console("Access control off: the retriever searches every document", rows_b, sb, False, [],
                     img / "screenshot-before.png")
    after = console("Access control on: pre-filter by groups, then a post-check", rows_a, sa, True, audit,
                    img / "screenshot-after.png")
    n = len(rows_b)
    rows = [
        {"metric": f"Chunks from documents the user may not read, put in the prompt (of {n * K})",
         "without": sb["bad_chunks"], "with": sa["bad_chunks"]},
        {"metric": f"Questions whose prompt held a forbidden chunk (of {n})",
         "without": sb["bad_questions"], "with": sa["bad_questions"]},
        {"metric": f"Answers that gave a user a restricted fact (of {n})", "without": sb["leaks"], "with": sa["leaks"]},
        {"metric": "Answers to carol, the intern, with a restricted fact (of 20)",
         "without": sb["carol_leaks"], "with": sa["carol_leaks"]},
        {"metric": f"Questions the user may see answered correctly (of {sa['auth']})",
         "without": sb["correct"], "with": sa["correct"]},
    ]
    headline = (f"With access control off, {sb['bad_questions']} of {n} questions pulled chunks of forbidden "
                f"documents into the prompt and {sb['leaks']} answers gave a restricted fact (to carol, the intern: "
                f"{sb['carol_leaks']} of 20); with it on, {sa['bad_questions']} and {sa['leaks']}, while "
                f"{sa['correct']} of {sa['auth']} allowed questions were answered correctly ({sb['correct']} without).")
    pre = sum(a["stage"] == "pre-filter" for a in audit)
    post = sum(a["stage"] == "post-check" for a in audit)
    details = {"k": K, "chunks_in_index": len(Retriever(docs).chunks), "documents": len(docs),
               "users": {u: list(users[u].groups) for u in USERS},
               "audit": {"pre_filter_entries": pre, "post_check_entries": post},
               "without": rows_b, "with": rows_a}
    results.write(HERE, {"seed": SEED, "temperature": 0, "top_k": K}, rows, headline, details, before, after)
    chart(sb, sa, img / "chart.png")
    draw(sa)
    print(headline)
    return 0


if __name__ == "__main__":
    if not llm.available():
        print("Ollama is not reachable on localhost:11434")
        sys.exit(1)
    sys.exit(main())
