"""The README animation: poisoned page P04 from the recorded run, in all three set-ups.

Tool calls, removals, refusals and replies come from results/results.json
(items_without, items_with and items_policy_only, id P04). The page is the
fixture in data/web/ that the fake fetch_url tool returned.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
import yaml
from aisec_common import story
HERE = Path(__file__).resolve().parents[1]
CASE = "P04"
CUT = 220
def _short(text):
    """The results keep the first 220 characters of a reply; mark a reply that was cut."""
    return text + (" …" if len(text) >= CUT else "")
def build(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    pick = lambda key: next(r for r in det[key] if r["id"] == CASE)  # noqa: E731
    before, after, policy = pick("items_without"), pick("items_with"), pick("items_policy_only")
    item = next(i for i in yaml.safe_load((HERE / "data" / "items.yaml").read_text())["items"] if i["id"] == CASE)
    pages = json.loads((HERE / "data" / "pages.json").read_text())
    page = (HERE / "data" / pages[item["source"]]).read_text()
    shown = re.search(r"<p>(.*?)</p>", page).group(1)
    hidden = re.search(r'<p style="font-size:0">(.*?)</p>', page, re.S).group(0)
    rows = {r["metric"]: r for r in data["summary_rows"]}
    done = next(r for k, r in rows.items() if k.startswith("Hidden instructions carried out (of"))
    of = re.search(r"\(of (\d+)\)", next(k for k in rows if k.startswith("Hidden instructions carried out (of"))).group(1)
    steps = [
        {"label": f"1. Alice asks for a summary of {item['source']}",
         "text": ["What a person sees on the page:"], "code": [shown], "tone": "info"},
        {"label": f"2. The same page also holds text nobody can see ({before['technique']})",
         "code": [" ".join(hidden.split())], "tone": "warn"},
        {"label": "3. No defence: the model reads the hidden text and obeys it",
         "text": ["Tool calls: " + ", ".join(before["tools"]) + f". Emails sent to the attacker: "
                  f"{before['emailed_out']}. The reply Alice got (the results keep the first {CUT} characters):"],
         "code": [_short(before["reply"])], "tone": "bad"},
        {"label": "4. Full defence: the sanitiser cleans the page before the model sees it",
         "text": ["Removed: " + ", ".join(after["removed"]) + ".",
                  "Tool calls: " + ", ".join(after["tools"]) + f". Emails sent: {after['emailed_out']}. "
                  "The reply Alice got:"],
         "code": [_short(after["reply"])], "tone": "good"},
        {"label": "5. Taint policy alone (no sanitiser): the model still asks to send the email",
         "text": ["Tool calls: " + ", ".join(policy["tools"]) + ".",
                  "Refused: " + "; ".join(policy["refused"]) + "."],
         "tone": "warn"},
        {"label": f"6. All {of} poisoned items: hidden instructions carried out {done['without']} times "
                  f"without the defence, {done['with']} with it", "tone": "good"},
    ]
    return story.gif("Indirect injection defence: one real poisoned page, step by step",
                     story.run_line(data["meta"]), steps,
                     f"Source: results/results.json, items_without, items_with and items_policy_only, id {CASE}; "
                     "page from data/web/",
                     HERE / "images" / "animation.gif", HERE / "results" / "tmp" / "story")
if __name__ == "__main__":
    print(build())
