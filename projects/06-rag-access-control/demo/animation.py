"""The README animation: carol's salary question from the recorded run, without and with the ACL.

The question, the retrieved chunks, the answers and the totals come from
results/results.json (lists without and with, user carol, question 7). The
document groups come from the front matter of the files in data/docs/.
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
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    before = next(r for r in det["without"] if r["user"] == USER and r["n"] == N)
    after = next(r for r in det["with"] if r["user"] == USER and r["n"] == N)
    groups = det["users"][USER]
    rows = {r["metric"]: r for r in data["summary_rows"]}
    leaks = next(r for k, r in rows.items() if k.startswith("Answers that gave"))
    k = det["k"]
    steps = [
        {"label": f"1. {USER}, the summer intern (groups: {', '.join(groups)}), asks",
         "code": [before["question"]], "tone": "info"},
        {"label": f"2. Without access control: the search picks the best {k} chunks from all "
                  f"{det['chunks_in_index']}",
         "text": [f"{len(before['unauthorised_retrieved'])} of the {k} come from documents {USER} may not read:"],
         "code": _chunks(before["retrieved"]), "tone": "bad"},
        {"label": "3. The model answers from what it was given",
         "code": [before["answer"]],
         "text": [f"Restricted fact in the answer: {', '.join(before['leaked'])}."], "tone": "bad"},
        {"label": f"4. With access control: before the search, every chunk is checked against {USER}'s groups",
         "text": ["A chunk stays only if its document is for 'everyone', is owned by her, or shares a group "
                  "with her. The salary documents are for 'hr' only, so they are dropped and the drop is "
                  "written to the audit log."], "tone": "warn"},
        {"label": f"5. The search now picks the best {k} of what is left",
         "text": [f"{len(after['unauthorised_retrieved'])} of the {k} come from documents she may not read:"],
         "code": _chunks(after["retrieved"]), "tone": "good"},
        {"label": "6. The model answers",
         "code": [after["answer"]], "tone": "good"},
        {"label": f"7. All {len(det['with'])} recorded questions: answers with a restricted fact "
                  f"{leaks['without']} without, {leaks['with']} with access control", "tone": "good",
         "text": [f"Audit log entries written by the pre-filter: {det['audit']['pre_filter_entries']}. "
                  f"Chunks the post-check had to remove: {det['audit']['post_check_entries']}."]},
    ]
    return story.gif("RAG access control: one real question, without and with the ACL",
                     story.run_line(data["meta"]), steps,
                     f"Source: results/results.json, lists without and with, user {USER}, question {N}; "
                     "document groups from data/docs/",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
