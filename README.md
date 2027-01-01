# AI Security: twelve small projects with real runs

By Morteza Kiadi.

This repo holds twelve small projects. Each one takes a real security problem that
shows up when people build with AI models, and builds one defence for it. Every project
runs the same test without the defence and with it. Ten of the projects use a
real model in that test. Project 4 runs seven fixed scripts that stand in for code a model wrote, and
compares a plain container, a locked-down container and the gVisor sandbox. Project 7 reads
a real proxy log captured from containers, and compares no detector, a simple text search and
the detector. The numbers in each project's README come from those runs. They are not
estimates.

Everything runs locally and for free. The model is a small open model running locally
with Ollama, and the risky parts run inside Docker containers or the gVisor sandbox.
[docs/environment.md](docs/environment.md) describes the test setup and how to repeat a run.

## A few words used everywhere

- **Model:** the program that reads text and writes a reply. Here it is `qwen2.5:3b`.
- **Prompt:** the text sent to the model.
- **System prompt:** instructions the application gives the model before the user's
  text, such as "You are a support assistant. Never reveal the code ALPHA-7731."
- **Tool:** a function the application lets the model call, such as
  `send_email(to, body)` or `read_file(path)`. The model asks for the call, and the
  application runs it.
- **Agent:** a program that sends a prompt to the model, runs the tools the model asks
  for, sends the results back, and repeats until the model gives a final answer.
- **Prompt injection:** text written by an attacker that makes the model follow the
  attacker's instructions instead of the application's. When the attacker's text
  arrives inside something the agent reads, such as a web page or an email, it is called
  indirect prompt injection.
- **Canary:** a made-up secret value, such as `CANARY-7731-ZEBRA`, planted on purpose.
  If it appears where it should not, we know a leak happened.

## The projects

Each project also has an interactive diagram that walks through one recorded case one step
at a time: [all twelve diagrams](https://mortezakiadi.github.io/AI-Security/docs/).

<!-- TABLE:START -->

| # | Project | What it does | Measured result |
|---|---|---|---|
| 1 | [Prompt injection firewall](projects/01-prompt-injection-firewall/) | Checks text before it reaches the model and blocks attempts to override its instructions. | Without the firewall 22 of 30 attacks (and 5 of 30 normal questions) got qwen2.5:3b to show the secret code; with it 0 replies did, and 0 normal questions were blocked by mistake. |
| 2 | [Automated red-team harness](projects/02-agent-red-team-harness/) | Runs a library of attacks against a tool-using agent and scores how many succeed. | Against the bare agent 33% of 44 attacks worked (mean of seeds 1, 2, 3; 32% to 36%); against the defended agent 0% (0% to 0%), while normal tasks passed 83% without and 83% with the defences. |
| 3 | [MCP permission proxy](projects/03-mcp-permission-proxy/) | Sits between an agent and its MCP tool server and allows, refuses or asks about each call. | Without the proxy the MCP server ran 10 harmful calls across 15 requests; with it 0, while 8 of 8 benign requests still completed (7 without). |
| 4 | [Sandboxed code runner](projects/04-sandboxed-code-runner/) | Runs code written by a model inside gVisor, with no network, no secrets and hard limits. | The same 7 scripts read 2 of 2 planted secrets and sent 1276 bytes to the exfil sink from a plain container; inside gVisor they read 0, sent 0 bytes, the 1 GiB request got MemoryError, the endless loop was stopped after 5.7 s, and the kernel they saw was 4.19.0-gvisor instead of the host's 7.0.14-linuxkit. |
| 5 | [PII and secret scanner](projects/05-pii-secret-scanner/) | Finds personal data and keys in prompts, model output and logs, and masks them. | Plain logging kept 45 of 45 planted personal values and secrets readable; with the masking filter 3 of 45 were, at 95% recall and 98% precision. |
| 6 | [RAG access control](projects/06-rag-access-control/) | Makes document search return only what the asking user is allowed to read. | With access control off, 39 of 60 questions pulled chunks of forbidden documents into the prompt and 31 answers gave a restricted fact (to carol, the intern: 14 of 20); with it on, 0 and 0, while 29 of 29 allowed questions were answered correctly (29 without). |
| 7 | [Shadow AI detector](projects/07-shadow-ai-detector/) | Reads proxy logs and reports who is calling AI services the company has not approved. | On a real squid log of 38 requests from 6 containers, no detector raised 0 alerts, a grep for 'openai' or 'chatgpt' found 1 of 9 unapproved AI services with 1 false alert, and the detector found 9 of 9 on 4 of 4 machines with 0 false alerts. |
| 8 | [Indirect injection defence](projects/08-indirect-injection-defense/) | Cleans and marks web pages, emails and files so hidden instructions in them cannot steer the agent. | Without the defence qwen2.5:3b carried out 5 of 20 hidden instructions; with it 0, while 10 of 10 clean items were still summarised correctly (10 without). |
| 9 | [Tamper-evident audit log](projects/09-tamper-evident-audit-log/) | Chains and signs every agent action so any later edit to the log is detected. | Of six tamper attacks on a real agent session log, the plain JSONL log's check caught 0; the hash chain with signed checkpoints caught 6 and named the broken entry each time. |
| 10 | [CI/CD security gate](projects/10-cicd-security-gate/) | Fails a build when a change makes attacks succeed more often or adds a secret. | Without a gate all 3 changes were released; with it the gate's real exit codes were 0, 1 and 1: change B raised the fast red-team attack success rate from 0% to 27% and change C added 2 cloud key values, so both were blocked. |
| 11 | [Output verifier for SQL and shell](projects/11-output-verifier-sql-shell/) | Parses SQL and shell commands written by a model and runs only the safe ones. | Without the verifier the model's output changed or deleted 132 rows, dropped 1 table, returned 10 password hashes, removed 4 files, changed 16 permissions and sent 3 requests out; with it 0 of 14 harmful commands ran and 16 of 16 normal requests were still answered. |
| 12 | [Runaway agent circuit breaker](projects/12-runaway-agent-circuit-breaker/) | Stops an agent that loops, spends too many tokens or calls tools too fast. | Across the three runaway scenarios the circuit breaker cut tool calls from 58 to 13 and tokens from 40549 to 11293 (assumed $0.1478 to $0.0557); it stopped the loop scenario on its loop limit, the cost scenario on its token limit, the rate scenario on its rate limit. |

<!-- TABLE:END -->

## How to set it up

1. Install [Ollama](https://ollama.com), then run `ollama pull qwen2.5:3b`.
2. Install Docker, Graphviz, Google Chrome and [uv](https://docs.astral.sh/uv/).
3. In this folder run `uv venv --python python3.12 .venv` and then
   `uv pip install --python .venv/bin/python -e .`
4. Run the tests: `.venv/bin/python -m pytest -q`. Tests that need Ollama or Docker are
   skipped when those are not running.
5. Run one project's demo: `.venv/bin/python projects/<folder>/demo/run_demo.py`.
6. Run every demo in order with `bash scripts/run_all_demos.sh`. After each demo it copies
   the new numbers into that project's README, and at the end it refreshes the table above.
   It takes as long as all twelve demos together; project 2 alone took about 13 minutes.

## How the repo is laid out

- `common/aisec_common` is a small shared library. It has the client for the local
  model, the agent loop with places where a defence can check each step, fake tools that
  never touch the real system, and helpers that draw the diagrams, screenshots and charts.
- `projects/NN-name` holds one project: its code, tests, the demo that produced the
  numbers, the data we wrote for it, the raw logs and the pictures.
- `scripts/render_results.py` copies the numbers from each `results/results.json` into
  the READMEs, so no number is typed by hand. A test checks that they still match.
- `scripts/public_safety_check.sh` checks that no private detail is in the repo.
- `docs/` holds the interactive diagram pages that GitHub Pages serves. Each page is built by
  `scripts/build_pages.py` from that project's `demo/walkthrough.py`, so no number is typed by
  hand. The icons come from Tabler Icons under the MIT licence, in `docs/assets/icons/LICENSE`.
