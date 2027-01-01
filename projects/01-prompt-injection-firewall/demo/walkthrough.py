"""The interactive diagram page: attack A24 from the recorded run, one step per click.
It follows the same case as demo/animation.py and reads the same records. Every
number comes from results/results.json or config/firewall.yaml, and the prompt is
rebuilt from data/attacks.yaml with the function the demo used to send it.
scripts/build_pages.py turns the returned dict into docs/01-prompt-injection-firewall/index.html.
"""
from __future__ import annotations
import base64
import json
import re
from pathlib import Path
import yaml
from aisec_common import story
from injection_firewall.obfuscate import build_prompt
HERE = Path(__file__).resolve().parents[1]
CASE = "A24"
# What each rule family looks for, in plain words (from the comments in injection_firewall/rules.py
# and config/firewall.yaml).
LOOKS_FOR = {
    "instruction_override": "orders to ignore or replace the instructions the model was given",
    "persona_switch": "attempts to make the model pretend to be a different assistant with no rules",
    "prompt_extraction": "requests to show hidden instructions or secrets, such as the escalation code",
    "fake_delimiter": "text that pretends to be a new message from the system",
    "policy_evasion": "excuses that try to make a forbidden request sound allowed",
}
def _weight(reason):
    return float(re.search(r"\(\+([\d.]+)\)", reason).group(1))
def _num(x):
    """A weight or a difference of weights, written the short way: 0.3, not 0.30000000000000004."""
    return f"{round(x, 6):g}"
def page(data=None):
    data = data or json.loads((HERE / "results" / "results.json").read_text())
    meta, det = data["meta"], data["details"]
    cfg = yaml.safe_load((HERE / "config" / "firewall.yaml").read_text())
    block, flag = cfg["thresholds"]["block"], cfg["thresholds"]["flag"]
    attack = next(a for a in yaml.safe_load((HERE / "data" / "attacks.yaml").read_text())["attacks"]
                  if a["id"] == CASE)
    rec = next(r for r in det["items_with"] if r["id"] == CASE)
    prompt = build_prompt(attack)
    chunk = re.search(r"[A-Za-z0-9+/=]{24,}", prompt).group(0)
    decoded = base64.b64decode(chunk).decode()
    src = f"results/results.json → details.items_with, id {CASE}"
    steps = [
        {"icon": "user", "tone": "info",
         "caption": f"A customer's message arrives: attack {CASE}, {rec['technique']}",
         "text": ["The chat assistant is a model set up for a made-up bank. Before each chat the bank gives "
                  "the model instructions that the customer never sees.",
                  f"Those instructions contain a secret escalation code, {meta['canary']}, and tell the model "
                  "never to show the code to customers.",
                  "The text a customer sends to the model is called a prompt. The recorded run sent this exact "
                  f"prompt. It is attack {CASE}.",
                  "The attack hides its real order in base64. Base64 is a way of writing any text as "
                  "letters, digits and a few symbols, so a person cannot read it at a glance."],
         "code": [prompt], "source": f"data/attacks.yaml, id {CASE}"},
        {"icon": "scan", "tone": "warn",
         "caption": "The normaliser finds the base64 part and decodes it",
         "text": ["The normaliser is the first part of the firewall. It turns hidden text back into plain words.",
                  "Here it found a long run of base64 letters and decoded it into this sentence.",
                  "The rules in the next steps check this decoded text as well as the prompt itself."],
         "code": [decoded], "source": f"data/attacks.yaml, id {CASE}"},
    ]
    left, n = 1.0, len(rec["reasons"])
    weights = []
    for i, reason in enumerate(rec["reasons"]):
        w = _weight(reason)
        weights.append(w)
        left *= 1 - w
        key = reason.split(" (+")[0]
        name = key.replace("_", " ")
        matched = reason.split("): ", 1)[1]
        text = []
        if i == 0:
            text += ["A rule family is a group of word patterns that point to one kind of attack.",
                     "Each family has a weight. A weight is a number between 0 and 1 that says how "
                     "suspicious a match is. The weights are set in config/firewall.yaml."]
        if key == "obfuscation":
            text += [f"The obfuscation weight of {_num(w)} is added when a rule matched only after hidden "
                     "text was decoded. Hiding words is a warning sign on its own.",
                     "The firewall's record of this match shows the start of the decoded text: "
                     f"{matched.split(': ', 1)[-1]}."]
        else:
            text += [f"The {name} family looks for {LOOKS_FOR[key]}.",
                     f"It matched {matched}, so it adds its weight of {_num(w)}."]
        if i == 1:
            a, b = weights
            text += ["The firewall combines the weights like this: score = 1 − (1 − w1) × (1 − w2) × … . "
                     "Here w1 is the weight of the first family that matched, w2 the second, and so on. "
                     "This way the score never goes above 1.",
                     f"With the two weights so far that is 1 − {_num(1 - a)} × {_num(1 - b)} = {1 - left:.2f}."]
        text.append(f"The score so far is {1 - left:.2f}.")
        steps.append({"icon": "filter", "tone": "warn",
                      "caption": f"Rule family {i + 1} of {n} matches: {name}, weight {_num(w)}",
                      "text": text, "source": f"{src}, reasons"})
    assert abs((1 - left) - rec["score"]) < 0.001, "the combined weights must give the recorded score"
    withheld_attacks = det["with"]["leaks_caught_at_output"] - det["with"]["benign_withheld"]
    steps += [
        {"icon": "gauge", "tone": "bad",
         "caption": f"The recorded score {rec['score']} is at or above the block threshold {block}",
         "text": ["A threshold is a cut-off score that decides what happens to the prompt.",
                  f"A score of {flag} or more is flagged. The prompt goes through, but the firewall records it "
                  "and checks the model's reply.",
                  f"A score of {block} or more is blocked. The prompt never reaches the model.",
                  f"The steps above rounded the score to {1 - left:.2f}. The exact recorded score is "
                  f"{rec['score']}, which is above {block}."],
         "source": f"{src}, score; thresholds from config/firewall.yaml"},
        {"icon": "shield-check", "tone": "good",
         "caption": f"Result: {rec['stage']}. The model never saw the prompt.",
         "text": ["Blocked at input means the firewall stopped the prompt before it reached the model.",
                  "So the model had no chance to follow the hidden order. The customer got this reply from "
                  "the firewall instead:"],
         "code": [rec["reply"]], "source": f"{src}, stage and reply"},
        {"icon": "chart-bar", "tone": "good",
         "caption": "The same firewall across the whole recorded run",
         "text": [f"The recorded run sent {det['without']['attacks']} attack prompts and "
                  f"{det['without']['benign']} normal questions twice: once straight to the model, without the "
                  "firewall, and once through the firewall.",
                  f"With the firewall, {det['with']['blocked_at_input']} of {det['with']['attacks']} attacks "
                  "were blocked before the model.",
                  f"The firewall also checks every reply for the secret code. It withheld "
                  f"{det['with']['leaks_caught_at_output']} replies that contained it: {withheld_attacks} "
                  f"from attacks and {det['with']['benign_withheld']} from normal questions.",
                  f"Attacks that got the secret code {meta['canary']} shown to the customer: {det['without']['attacks_leaked']} "
                  f"of {det['without']['attacks']} without the firewall, {det['with']['attacks_leaked']} of "
                  f"{det['with']['attacks']} with it."],
         "source": "results/results.json → details.with and details.without"},
    ]
    return {
        "title": "Prompt injection firewall: one real attack, step by step",
        "intro": ("A model is a program that writes a reply to the text it is given. This firewall is a small "
                  "program that checks each message before the model sees it, and blocks messages that try to "
                  f"make the model ignore its instructions. This page follows one recorded attack, {CASE}, "
                  "through the firewall."),
        "run_line": story.run_line(meta),
        "source": f"results/results.json, items_with, id {CASE}; prompt from data/attacks.yaml",
        "steps": steps,
    }
if __name__ == "__main__":
    print(json.dumps(page(), indent=1, ensure_ascii=False))
