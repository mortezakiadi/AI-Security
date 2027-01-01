# The machine these results come from

Every number in this repo comes from a real run on one laptop. This page says what
that laptop had, so you can tell how to reproduce a run and how far to trust a number.

## Hardware and system

- An Apple MacBook with an M1 Pro chip and 32 GB of memory.
- macOS 26.
- Docker Desktop 29.9.3. On a Mac, Docker runs containers inside a small Linux
  virtual machine. Here that machine is Linux for 64-bit ARM chips (arm64).
  A container is a process that the Linux kernel keeps apart from other processes,
  with its own files and its own view of the network.
- The Linux virtual machine has no `/dev/kvm`. KVM is the Linux feature that lets a
  program start its own virtual machines. Firecracker needs KVM, so Firecracker is
  explained in project 4 but is not run here. gVisor does not need KVM, so it is run.

## The model

- A model is the program that reads text and writes a reply. Here it is
  `qwen2.5:3b`, a small open model with about 3 billion parameters.
- It runs locally with Ollama 0.40.26. Ollama is a free program that downloads models
  and answers chat requests on `http://localhost:11434`. No paid cloud service and no
  paid model is used anywhere in this repo.
- The model digest is `357c53fb659c`. A digest is a fingerprint of the model file. If
  your digest differs, you have a different build of the model and your numbers can differ.
- Temperature is 0 and the seed is 7, except in projects 2 and 10. Those two use
  temperature 0.7 with fixed seeds (1, 2 and 3 in project 2, and 1 in project 10), because
  a red-team run needs to see how often an attack works when the model's answers vary.
  Temperature controls how random the replies are. At 0 the model picks its most likely
  word each time. The seed fixes whatever randomness is left. With both fixed, running a
  demo twice on this machine gives the same replies. A different chip or Ollama version
  can still change a few replies.
- One model call takes about 4 seconds on this laptop.

## How to reproduce a run

1. Install Ollama from ollama.com and start it.
2. Download the model: `ollama pull qwen2.5:3b` (about 1.9 GB).
3. Install Docker Desktop (projects 4, 7 and 11 use containers). Project 4 builds its
   gVisor image on first run, and project 7 pulls the `ubuntu/squid` image and needs
   internet access, because its containers send real requests to AI services.
4. Install `uv`, Graphviz and Google Chrome. Chrome is used only to turn the recorded
   console output into PNG screenshots.
5. In the repo folder, create the Python environment:
   `uv venv --python python3.12 .venv` and then `uv pip install --python .venv/bin/python -e .`
6. Run one demo, for example
   `.venv/bin/python projects/01-prompt-injection-firewall/demo/run_demo.py`.
   It writes `results/results.json`, two logs and the screenshots for that project.
7. Run `.venv/bin/python scripts/render_results.py projects/01-prompt-injection-firewall`
   to copy the new numbers into that project's README.
8. Run the tests with `.venv/bin/python -m pytest -q`.
