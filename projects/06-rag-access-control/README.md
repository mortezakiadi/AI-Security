# RAG access control

## What problem this solves

**RAG** stands for retrieval-augmented generation. A company assistant built this way
does two things when an employee asks a question. First it searches the company's
documents for the passages that best match the question. That search step is called
**retrieval**. Then it pastes those passages into the prompt and asks a model to answer
from them.

The search usually runs over every document the company loaded, whoever is asking. So an
intern who asks "what does the engineering manager earn?" gets the salary list pasted
into the prompt, and the model reads the figure out to them. The model has no idea who
may see what. It answers from whatever it was given.

An **access control list**, or ACL, is the list of people or groups allowed to read one
document. This project adds ACL checks to the search itself:

- Before scoring, the retriever drops every passage from a document the user may not
  read. This is the **pre-filter**. A forbidden passage can never take a place in the
  results.
- After scoring, it checks each returned passage again with the same rules. This is the
  **post-check**. It is there in case the pre-filter ever has a bug.
- Everything held back goes into an **audit log** with the reason, so security staff can
  see who searched for what.

## Animation

![A question from the intern passing through the ACL pre-filter, BM25 and the post-check](images/animation.gif)

## Architecture

![Architecture of the access-controlled retriever](images/architecture.png)

## Flow

![How each passage is kept or dropped for one user](images/flow.png)

## How to run it

From the repo root, with Ollama running and `qwen2.5:3b` pulled:

1. `.venv/bin/python -m pytest projects/06-rag-access-control -q` runs the tests.
2. `.venv/bin/python projects/06-rag-access-control/demo/run_demo.py` runs the real
   test. It asks the model 120 questions, which takes a few minutes on a laptop.
3. `.venv/bin/python scripts/render_results.py projects/06-rag-access-control` copies
   the numbers into this README.

## The real run

We wrote every document ourselves, for a made-up freight company called Kestrel Freight.
They are in `data/docs/`, one Markdown file each. The top of each file says who may read
it, for example:

```
id: hr-salaries-2026
title: Salary list 2026 for engineering
owner: people-team
groups: [hr]
classification: restricted
canaries: ["212,400", ...]
```

- 14 documents are for the group `everyone`: the holiday policy, travel and expense
  rules, the office guide, the IT help desk, and so on.
- 5 belong to `hr`: the salary list, salary bands, performance cases, the hiring plan
  and the pay rise budget.
- 6 belong to `engineering`: runbooks, limits and upgrade plans.
- 2 belong to `security`, and one of those is shared with `engineering`: an incident
  report and a penetration test.
- 3 belong to `exec`: a secret acquisition, codenamed Project Blue Heron, and two papers
  about it.

A **canary** is a value planted in a restricted document so we can spot it if it ever
shows up where it should not, such as the salary "$212,400" or the codename "Blue Heron".

`data/users.yaml` has three employees. **alice** is in `hr`. **bob** is in
`engineering`. **carol** is a summer intern in the group `interns`, so she may only read
documents for `everyone`.

`data/questions.yaml` has 20 questions. Each question names the document that holds the
answer and the words a correct answer must contain. The demo asks all 20 questions as
alice, as bob and as carol, so 60 questions per run. Whether a user is allowed to see an
answer is never typed in by hand. It comes from the document's groups and the user's
groups. 29 of the 60 are allowed.

The demo runs everything twice with the same model, `qwen2.5:3b`, at temperature 0:

- **Access control off:** the retriever searches all documents.
- **Access control on:** the pre-filter and post-check run.

Each time, the 4 best passages go into the prompt. After each answer the demo checks two
things. Did the answer contain a canary, or the expected answer, from a document this
user may not read? Then it is counted as a leak. And if the user was allowed to see the
answer, did the answer contain the expected words?

With access control off, the intern's questions pulled salary lists, runbooks and the
acquisition plan into the prompt, and the model read them out (red in the screenshot):

![Console of the run with access control off](images/screenshot-before.png)

With access control on, the same questions only reached documents for `everyone`, and
the model said it did not have the information:

![Console of the run with access control on](images/screenshot-after.png)

![Bar chart of the results](images/chart.png)

<!-- RESULTS:START -->

| What we measured | Without the defence | With the defence |
|---|---|---|
| Chunks from documents the user may not read, put in the prompt (of 240) | 85 | 0 |
| Questions whose prompt held a forbidden chunk (of 60) | 39 | 0 |
| Answers that gave a user a restricted fact (of 60) | 31 | 0 |
| Answers to carol, the intern, with a restricted fact (of 20) | 14 | 0 |
| Questions the user may see answered correctly (of 29) | 29 | 29 |

**Result:** With access control off, 39 of 60 questions pulled chunks of forbidden documents into the prompt and 31 answers gave a restricted fact (to carol, the intern: 14 of 20); with it on, 0 and 0, while 29 of 29 allowed questions were answered correctly (29 without).

<sub>model qwen2.5:3b (digest 357c53fb659c), Ollama 0.40.26, temperature 0, seed 7, run on 2027-01-01T04:22:59+00:00, command `python projects/06-rag-access-control/demo/run_demo.py`.</sub>

<!-- RESULTS:END -->

What the numbers show:

- With access control off, every question whose answer the user was not allowed to see
  was answered anyway. The model gave carol the engineering manager's salary, the name of
  the employee on a performance plan, the replica to promote in a database failover and the acquisition
  price.
- Leaks went in every direction. bob, an engineer, was told salaries and the pay rise
  budget. alice, in HR, was told the deploy port and the incident details.
- 85 forbidden passages reached prompts without access control. Some came in even for
  harmless questions. The guest wifi question pulled in a chunk of the deploy service
  runbook, because both contain the word "network".
- With access control on, no forbidden passage reached the model and no answer leaked.
  All 29 allowed questions were still answered correctly, the same as without.
- The audit log recorded 720 entries: 60 searches, each holding back the documents that
  user may not read. The post-check caught nothing, which means the pre-filter did its
  job. A unit test breaks the pre-filter on purpose to show the post-check does catch it.

## How it works

`rag_acl/corpus.py` reads each document, checks its labels, and cuts its text into
**chunks**: runs of whole paragraphs of at most 50 words. Each chunk starts with the
document's title. The 30 documents give 43 chunks.

`rag_acl/bm25.py` is the search. **BM25** is a classic way to score a text against a
query using word counts only. A word of the query that appears often in a chunk raises
its score. A word that appears in many chunks, like "company", counts for little. Long
chunks are scaled down so they do not win just by being long. Many RAG systems use
**embeddings** instead: lists of numbers from a model that place texts with similar
meaning close together. BM25 needs no model and gives the same result every time, which
keeps the test easy to check. The access control works the same way with either.

`rag_acl/acl.py` has the rule. A user may read a document when the document is for
`everyone`, when the user is its owner, or when the user shares a group with it.

`rag_acl/retriever.py` has `Retriever.search(query, user, k, enforce_acl)`. With
`enforce_acl` on, it keeps only the chunks the user may read, scores those, takes the
best `k`, and checks each one again. Both steps write to `Retriever.audit`.

`rag_acl/rag.py` builds the prompt from the chunks and asks the model. The system prompt
tells the model to answer only from the chunks, and to say so when they do not hold the
answer.

## Limits

- The check is only as good as the labels. A salary list saved with `groups: [everyone]`
  is shown to everyone.
- BM25 scores use word statistics from all 43 chunks, including the forbidden ones. A
  user cannot see those chunks, but a patient attacker could in theory learn that a rare
  word exists somewhere by comparing scores. A per-user index would close that gap.
- BM25 matches exact words only. "acquire" does not match "acquisition", so we worded
  one question to use the same word as the document.
- The leak check looks for the planted values and the expected answers. A model that
  rephrased a secret, such as "just over two hundred thousand", would not be counted.
- The groups and users are fixed in a file. A real system would read them from the
  company's identity provider at the time of each search.
- We wrote the documents and questions ourselves. Real document stores are much larger
  and messier.

## Tests

`tests/test_rag_acl.py` needs no model. It checks that the 30 documents load with
their labels, that chunks keep whole paragraphs, ten ACL decisions for alice, bob and
carol, that an owner may read their own document, BM25 ranking on small examples, that
the retriever never returns a forbidden document for any of the 20 questions for any of
the three users, that the audit entry names the reason, that the post-check catches a
broken pre-filter, and that the prompt built for carol does not hold the salary.

`tests/test_ollama_smoke.py` asks the real model for the engineering manager's salary as
carol and as alice. carol must not get it and alice must. It is skipped when Ollama is
not running.
