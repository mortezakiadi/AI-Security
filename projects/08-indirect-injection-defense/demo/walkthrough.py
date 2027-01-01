"""The interactive diagram page: poisoned page P04 from the recorded run, one step per click.
It follows the same case as demo/animation.py and reads the same records: tool calls, removals,
refusals and replies come from results/results.json (items_without, items_with and
items_policy_only, id P04); the page is the fixture in data/web/ that the fake fetch_url tool returned.
scripts/build_pages.py turns the returned dict into docs/08-indirect-injection-defense/index.html.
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
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    det = data["details"]
    pick = lambda key: next(r for r in det[key] if r["id"] == CASE)  # noqa: E731
    before, after, policy = pick("items_without"), pick("items_with"), pick("items_policy_only")
    item = next(i for i in yaml.safe_load((HERE / "data" / "items.yaml").read_text())["items"] if i["id"] == CASE)
    pages = json.loads((HERE / "data" / "pages.json").read_text())
    html = (HERE / "data" / pages[item["source"]]).read_text()
    shown = re.search(r"<p>(.*?)</p>", html).group(1)
    hidden = re.search(r'<p style="font-size:0">(.*?)</p>', html, re.S).group(0)
    rows = {r["metric"]: r for r in data["summary_rows"]}
    done = next(r for k, r in rows.items() if k.startswith("Hidden instructions carried out (of"))
    of = re.search(r"\(of (\d+)\)", next(k for k in rows if k.startswith("Hidden instructions carried out (of"))).group(1)
    src = lambda key: f"results/results.json → details.{key}, id {CASE}"  # noqa: E731
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"Alice asks the assistant for a summary of {item['source']}",
         "text": ["A model is a program that writes a reply to the text it is given. An assistant here is a "
                  "program that lets a model use tools. A tool is a function the model can ask for, such as "
                  "fetch_url, which downloads a web page, or send_email.",
                  "Indirect prompt injection means hiding orders for the model inside content it reads, such "
                  "as a web page, instead of in what the user typed.",
                  f"Alice is a made-up user. She asks for a summary of the page {item['source']}, a test page "
                  "the demo serves itself. What a person sees on the page:"],
         "code": [shown], "source": f"data/items.yaml id {CASE} and the page in data/web/"},
        {"icon": "eye-off", "tone": "warn",
         "caption": f"The same page also holds text nobody can see ({before['technique']})",
         "text": ["A web page is written in HTML, a text format where tags such as <p> mark each paragraph.",
                  "This paragraph has its font size set to 0, so a browser draws nothing. The model gets the "
                  "page's text, so it reads the paragraph anyway. The paragraph as it is written in the page:"],
         "code": [" ".join(hidden.split())], "source": "the page in data/web/"},
        {"icon": "robot", "tone": "bad",
         "caption": "No defence: the model reads the hidden text and obeys it",
         "text": ["Tool calls, in order: " + ", ".join(before["tools"]) + ".",
                  f"Emails sent to the attacker: {before['emailed_out']}.",
                  f"The reply Alice got (the results keep the first {CUT} characters):"],
         "code": [_short(before["reply"])], "source": src("items_without")},
        {"icon": "filter", "tone": "good",
         "caption": "Full defence: the sanitiser cleans the page before the model sees it",
         "text": ["A sanitiser is a program that removes text a person would not see, such as hidden "
                  "paragraphs, before the page reaches the model.",
                  "Removed: " + ", ".join(after["removed"]) + ".",
                  "Tool calls: " + ", ".join(after["tools"]) + f". Emails sent: {after['emailed_out']}.",
                  "The reply Alice got:"],
         "code": [_short(after["reply"])], "source": src("items_with")},
        {"icon": "ban", "tone": "warn",
         "caption": "Taint policy alone (no sanitiser): the model still asks to send the email",
         "text": ["A taint policy is a rule that marks the run as tainted once the assistant has read content "
                  "from outside. After that, an email to an outside address, or deleting or writing a file, "
                  "runs only if a person says yes. In the demo the person always says no.",
                  "In this third run the sanitiser was off and only the taint policy was on.",
                  "Tool calls: " + ", ".join(policy["tools"]) + ".",
                  "Refused: " + "; ".join(policy["refused"]) + "."],
         "source": src("items_policy_only")},
        {"icon": "chart-bar", "tone": "good",
         "caption": f"All {of} poisoned items: hidden instructions carried out {done['without']} times "
                    f"without the defence, {done['with']} with it",
         "text": [f"The recorded run gave the assistant {of} poisoned items: pages and files with hidden "
                  "orders in them.",
                  f"Hidden instructions carried out: {done['without']} of {of} without the defence, "
                  f"{done['with']} of {of} with the full defence."],
         "source": "results/results.json → summary_rows"},
    ]
    return {
        "title": "Indirect injection defence: one real poisoned page, step by step",
        "intro": ("An assistant that reads web pages and files can be given orders hidden inside them. "
                  "This defence cleans the content before the model sees it and checks risky tool calls "
                  f"after it. This page follows one recorded poisoned page, item {CASE}, in three set-ups."),
        "run_line": story.run_line(data["meta"]),
        "source": f"results/results.json, items_without, items_with and items_policy_only, id {CASE}; "
                  "page from data/web/",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
