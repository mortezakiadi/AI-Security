"""The interactive diagram page: carol's salary question (question 7) from the recorded run, one step per click.
It follows the same case as demo/animation.py and reads the same records: the question,
the retrieved chunks, the answers and the totals come from results/results.json, and the
document groups from the front matter of the files in data/docs/.
scripts/build_pages.py turns the returned dict into docs/06-rag-access-control/index.html.
"""
from __future__ import annotations
import json
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
USER, N = "carol", 7
def _groups(doc_id):
    text = (HERE / "data" / "docs" / f"{doc_id}.md").read_text()
    return yaml.safe_load(text.split("---")[1])["groups"]
def _chunks(ids):
    return [f"{d}  (groups: {', '.join(_groups(d))})" for d in ids]
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["without"] if r["user"] == USER and r["n"] == N)
    after = next(r for r in det["with"] if r["user"] == USER and r["n"] == N)
    groups = det["users"][USER]
    rows = {r["metric"]: r for r in data["summary_rows"]}
    leaks = next(r for k, r in rows.items() if k.startswith("Answers that gave"))
    k = det["k"]
    forbidden = ", ".join(sorted({g for d in before["unauthorised_retrieved"] for g in _groups(d)}))
    without_src = f"results/results.json → details.without, user {USER}, question {N}"
    with_src = f"results/results.json → details.with, user {USER}, question {N}"
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"{USER}, the summer intern (groups: {', '.join(groups)}), asks a question",
         "text": ["RAG stands for retrieval-augmented generation. A company assistant built this way first "
                  "searches the company's documents for the passages that best match a question. Then it "
                  "pastes those passages into the text it gives a model, and the model answers from them.",
                  "A model is a program that writes a reply to the text it is given. A chunk is one passage "
                  "cut from a document, so the search can pick just the parts that match.",
                  "Each document says which groups of people may read it. "
                  f"{USER} is a made-up summer intern. Her only group is {', '.join(groups)}. She asked:"],
         "code": [before["question"]], "source": f"{without_src}, question; results/results.json → details.users"},
        {"icon": "database", "tone": "bad",
         "caption": f"Without access control, the search picks the best {k} chunks from all "
                    f"{det['chunks_in_index']}",
         "text": [f"The company's documents are cut into {det['chunks_in_index']} chunks. Without access control "
                  "the search looks at all of them, whoever is asking.",
                  f"{len(before['unauthorised_retrieved'])} of the {k} chunks it picked come from documents "
                  f"{USER} may not read. Each line shows the document and the groups allowed to read it:"],
         "code": _chunks(before["retrieved"]), "source": f"{without_src}, retrieved; groups from data/docs/"},
        {"icon": "robot", "tone": "bad",
         "caption": "The model answers from what it was given",
         "text": ["The model has no idea who is asking or who may see what. It answers from the chunks it "
                  "was given:",
                  f"Restricted fact in the answer: {', '.join(before['leaked'])}. That figure comes from a "
                  f"document only the {', '.join(_groups(before['target']))} group may read."],
         "code": [before["answer"]], "source": f"{without_src}, answer and leaked"},
        {"icon": "filter", "tone": "warn",
         "caption": f"With access control, every chunk is checked against {USER}'s groups first",
         "text": ["Access control means checking who may read what. Here the check runs before the search "
                  "scores anything. That check is called the pre-filter.",
                  "A chunk stays only if its document is for everyone, is owned by the person asking, or shares "
                  f"a group with them. The salary documents are for {forbidden} only, and {USER}'s group is "
                  f"{', '.join(groups)}, so those chunks are dropped.",
                  "Each drop is written to the audit log. The audit log is a record of everything held back, "
                  "with the reason, so security staff can see who searched for what."],
         "source": "the access rule from this project's README and code"},
        {"icon": "database", "tone": "good",
         "caption": f"The search picks the best {k} of what is left: "
                    f"{len(after['unauthorised_retrieved'])} of {k} forbidden",
         "text": [f"{len(after['unauthorised_retrieved'])} of the {k} chunks it picked come from documents "
                  f"{USER} may not read. The chunks it picked:"],
         "code": _chunks(after["retrieved"]), "source": f"{with_src}, retrieved; groups from data/docs/"},
        {"icon": "robot", "tone": "good",
         "caption": "The model answers without the salary",
         "text": [f"None of the {k} chunks the model was given comes from a document {USER} may not read, so "
                  "the restricted salary figure was not in front of it. Its answer:"],
         "code": [after["answer"]], "source": f"{with_src}, answer"},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"All {len(det['with'])} recorded questions: answers with a restricted fact "
                    f"{leaks['without']} without, {leaks['with']} with access control",
         "text": [f"The recorded run asked {len(det['with'])} questions for {len(det['users'])} made-up users, once without "
                  "access control and once with it.",
                  f"Answers that gave a user a restricted fact: {leaks['without']} without access control, "
                  f"{leaks['with']} with it.",
                  f"Audit log entries written by the pre-filter: {det['audit']['pre_filter_entries']}.",
                  "After the search, a second check called the post-check tests each picked chunk again with "
                  "the same rule, in case the pre-filter ever has a bug. Chunks the post-check had to remove: "
                  f"{det['audit']['post_check_entries']}."],
         "source": "results/results.json → summary_rows and details.audit"},
    ]
    return {
        "title": "RAG access control: one real question, without and with the ACL",
        "intro": ("A company assistant that searches documents can hand anyone a passage they should not see. "
                  "This project makes the search return only what the person asking may read. An ACL, or "
                  "access control list, is the list of groups allowed to read one document. This page follows "
                  f"one recorded question from {USER}, question {N}, without and with access control."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, lists without and with, user {USER}, question {N}; "
                  "document groups from data/docs/",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
