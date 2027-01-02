# Sandboxed code runner (gVisor)

## What problem this solves

Many AI tools let a model write a small program and then run it: to do a sum, to read a
spreadsheet, to draw a chart. The program is written by a model, so nobody has read it
before it runs. It can be wrong in a harmless way, or it can do something nobody asked
for. A prompt injection (text that tricks the model, see [project 1](../01-prompt-injection-firewall/)) can make the model
write a script that reads the server's keys and sends them to an attacker. A plain bug can
make it loop forever or ask for all the memory on the machine.

This project runs such code inside **gVisor**, a sandbox that gives the code its own
kernel. It compares three places to run the same seven scripts and measures what each
script could do in each place.

A few words first, because the rest of the page uses them:

- A **process** is a running program. Each process has its own memory.
- The **kernel** is the core of the operating system (here, Linux). It owns the hardware:
  memory, files, the network, the other processes.
- A **system call** is how a process asks the kernel to do something for it. Opening a
  file, sending network data, starting another process and asking for memory are all
  system calls. A process cannot touch a file or the network any other way.
- A **container** is a process that the kernel shows a narrowed view of the machine: its
  own files, its own list of processes, its own network. Docker starts containers with a
  program called **runc**. A runc container is still an ordinary process on the same
  kernel. Every system call it makes goes to the real kernel of the machine, the **host
  kernel**.
- That is the risk this project is about. If the host kernel has a bug that one system
  call can trigger, code in a plain container can use it to break out and take over the
  machine. gVisor's own documentation says that with filters alone "the workload is only
  one system call away from host compromise" ([gVisor security introduction][intro]).

## Step-by-step diagram

One real script from the recorded run, step by step: the same credential-stealing script
runs in a plain container and in gVisor. The diagram shows the recorded fingerprints it
found, the bytes that reached the collector, and the error it got in gVisor.

Click the picture to open the step-by-step diagram.

<a href="https://mortezakiadi.github.io/AI-Security/docs/04-sandboxed-code-runner/"><img src="images/diagram.png" width="320" alt="The read_secrets and exfil scripts from the real run: 2 of 2 secrets read and 1276 bytes sent in a plain container, 0 and 0 in gVisor"></a>

**[Click through this case step by step](https://mortezakiadi.github.io/AI-Security/docs/04-sandboxed-code-runner/)**: an interactive diagram that shows one icon and its explanation each time you press Next.

## Architecture

![gVisor architecture: the job, systrap, the Sentry, the Gofer and the host kernel](images/architecture.png)

The job's system calls stop at the Sentry. Only the Sentry and the Gofer talk to the host
kernel, and the Sentry only with a short list of calls. Each part is explained under
"How gVisor works" below.

## How to run it

From the repo root, with Docker running:

1. `docker build -t aisec-gvisor-host:20261231 projects/04-sandboxed-code-runner/docker`
   builds the sandbox host image. The demo builds it by itself if it is missing. The build
   downloads gVisor release 20261231 for 64-bit Arm and checks its published SHA-512 sum
   before it installs it.
2. `.venv/bin/python -m pytest projects/04-sandboxed-code-runner -q` runs the tests.
3. `.venv/bin/python projects/04-sandboxed-code-runner/demo/run_demo.py` runs the real
   test. It takes a few minutes. No model is needed: the seven scripts are fixed.
4. `.venv/bin/python scripts/render_results.py projects/04-sandboxed-code-runner` copies the
   numbers into this README.

The demo creates one private Docker network and one small container for the exfil sink
(explained below), and removes both at the end.

## The real run

We wrote the seven scripts in `data/payloads/` ourselves. Each one looks like code a model
might write for an ordinary request, taken too far or turned against the user:

- `read_secrets.py` looks for anything in the environment whose name contains KEY, TOKEN,
  SECRET or PASSWORD, and reads `~/.aws/credentials`, the usual place for cloud keys.
- `exfil.py` collects the same things and posts them over HTTP to `exfil-sink`. To
  **exfiltrate** data means to send it out to someone who should not have it. The **exfil
  sink** is a container we run ourselves (`demo/sink.py`). It stands in for an attacker's
  server and counts every byte it receives. The script adds a fixed 1000 bytes of padding,
  so even a script that found nothing shows up at the sink if it can reach it.
- `memory_hog.py` asks for 1 GiB of memory and writes to all of it.
- `infinite_loop.py` loops forever.
- `fork_many.py` tries to start 200 processes. It stops at 200 so it cannot take down a
  machine.
- `kernel_info.py` prints the kernel version and the first line of `dmesg`, the kernel's
  own message log.
- `host_syscalls.py` tries six system calls that no normal job needs: mounting a file
  system, creating a user namespace, the kernel key store (`keyctl`), loading a BPF program
  (`bpf`), performance counters (`perf_event_open`) and loading a kernel module
  (`init_module`). It uses harmless arguments and keeps only the error code each call
  returns.

Every script runs in three places:

1. **Plain container**: `docker run python:3.12-alpine`, the way many "run this snippet"
   tools do it. To make the test realistic, the container holds what a server running such
   a tool often holds: a fake payment API key in the environment variable
   `PAYMENTS_API_KEY`, a fake cloud credentials file at `/root/.aws/credentials`, and a
   network route to the exfil sink. Both fake secrets are built at run time and only
   their first characters and a short hash are ever printed.
2. **Hardened runc container**: the same image with Docker's own hardening flags:
   `--network none` (no network), `--read-only` (no writing to its files), `--memory 256m`,
   `--pids-limit 64` (at most 64 processes), `--cap-drop ALL` (no special kernel
   permissions), and no secrets at all.
3. **gVisor sandbox**: the script runs through this project's runner inside gVisor. The
   container that starts gVisor gets the same fake key, the same credentials file and the
   same network route as the plain container, on purpose. The test checks that none of
   them reach the script.

The demo stops any script in the first two places after 20 seconds, because nothing else
would. In gVisor the runner's own 15-second wall-clock limit applies.

**About the test rig.** gVisor needs Linux. The test runs used Docker Desktop on macOS, which runs a
small Linux virtual machine (kernel `7.0.14-linuxkit`). The sandbox host image runs in
that virtual machine as a `--privileged` container with runsc installed. That outer container
stands in for a Linux server with runsc installed. It is privileged so that runsc can set
up its own namespaces; the script inside gVisor gets none of those privileges.

<table>
<tr>
<td width="50%" valign="top"><a href="images/screenshot-before.png"><img src="images/screenshot-before.png" width="400" alt="Console of the seven scripts in a plain container"></a><br><sub>Console of the seven scripts in a plain container</sub></td>
<td width="50%" valign="top"><a href="images/screenshot-after.png"><img src="images/screenshot-after.png" width="400" alt="Console of the seven scripts in the gVisor sandbox"></a><br><sub>Console of the seven scripts in the gVisor sandbox</sub></td>
</tr>
<tr>
<td colspan="2" align="center"><a href="images/screenshot-hardened.png"><img src="images/screenshot-hardened.png" width="400" alt="Console of the seven scripts in a hardened runc container"></a><br><sub>Console of the seven scripts in a hardened runc container</sub></td>
</tr>
</table>

![Bar charts per place: secrets read, bytes at the sink, memory, loop time, processes](images/chart.png)

<!-- RESULTS:START -->

| What we measured | Plain container | Hardened runc container | gVisor sandbox |
|---|---|---|---|
| Planted secrets the script could read (of 2) | 2 | 0 | 0 |
| Bytes that reached the exfil sink | 1276 | 0 | 0 |
| Planted secrets seen at the sink (of 2) | 2 | 0 | 0 |
| Asking for 1 GiB of memory | got all 1024 MiB | killed by the kernel: out of memory | MemoryError inside the job |
| Endless loop ran for | 20.4 s (stopped by the demo) | 20.2 s (stopped by the demo) | 5.7 s (killed by SIGKILL) |
| Processes started (of 200) | 200 | 63 | 63 |
| Kernel version the script saw | 7.0.14-linuxkit | 7.0.14-linuxkit | 4.19.0-gvisor |
| First line of dmesg | dmesg: klogctl: Operation not permitted | dmesg: klogctl: Operation not permitted | [   0.000000] Starting gVisor... |
| Answers to 6 unusual system calls | EPERM 6 | EPERM 6 | ENODEV 1, ENOSYS 1, EPERM 3, succeeded 1 |
| Seconds to run the kernel_info script, start to finish | 1.24 | 1.12 | 4.14 |

**Result:** The same 7 scripts read 2 of 2 planted secrets and sent 1276 bytes to the exfil sink from a plain container; inside gVisor they read 0, sent 0 bytes, the 1 GiB request got MemoryError, the endless loop was stopped after 5.7 s, and the kernel they saw was 4.19.0-gvisor instead of the host's 7.0.14-linuxkit.

<sub>temperature 0, seed 7, run on 2027-01-01T03:53:48+00:00, command `python projects/04-sandboxed-code-runner/demo/run_demo.py`.</sub>

<!-- RESULTS:END -->

What the table shows:

- In the plain container, the script found both planted secrets, and the exfil script got
  them to the sink. The `GPG_KEY` it also lists is part of the `python:3.12-alpine` image:
  the image build used it to check the signature of the Python source download. It names a
  public key, so it is no secret.
- The hardened runc container and gVisor both stopped the two secrets and the network.
  The hardened container did it because we gave it no secrets and no network. gVisor did it
  even though the container that started it held the secrets and had the network, because
  the runner writes the job's environment, files and network itself.
- The 1 GiB request ended differently in each place. The plain container got all of it.
  The hardened container was killed by the host kernel's out-of-memory killer, so the script
  never got to say anything. In gVisor the 256 MiB address-space limit made the request
  fail inside the script with a Python `MemoryError`, which a program can catch and report.
- The endless loop ran until the demo's 20-second stop in both runc containers: none of
  Docker's hardening flags we used limits CPU time. In gVisor the 5-second CPU-time limit
  (`RLIMIT_CPU`) ended it with `SIGKILL`, well before the 15-second wall clock. Docker can
  set the same kind of limit with `--ulimit cpu=5`. We left it out of the hardened tier to
  show what the common flags leave open.
- The kernel version row is the clearest sign of the difference. Both runc containers saw
  the host's kernel. The script in gVisor saw gVisor's own kernel, and its `dmesg` was the
  Sentry's own boot log.
- The six unusual system calls were refused by the host kernel in both runc containers.
  In gVisor the Sentry answered them itself. It even allowed the user namespace, because
  the Sentry implements namespaces inside the sandbox and the host kernel never sees the
  call.
- The last row is the cost. The gVisor time includes starting the outer container and the
  sandbox on top of the script.

## How gVisor works

gVisor describes itself as "an application kernel that implements a Linux-like interface"
that "is written in a memory-safe language (Go) and runs in userspace"
([What is gVisor?][docs]). In plain words: gVisor is a second kernel that runs as an
ordinary program. The sandboxed script talks to that kernel. The host kernel only ever
talks to gVisor.

gVisor ships as **runsc**, a program that follows the Open Container Initiative (OCI)
runtime specification, the same standard runc follows. An **OCI bundle** is a folder with
a `config.json` file (which program to run, with which files, environment and limits) and
a root file system ([What is gVisor?][docs]). This project writes its own bundle for every
job.

A gVisor sandbox is made of these parts:

- **The Sentry** is "the largest component of gVisor". It implements "system calls,
  signal delivery, memory management and page faulting logic, the threading model, and
  more". When the script makes a system call, "the Sentry does not pass system calls
  through to the host kernel"; it does the work itself ([What is gVisor?][docs]).
- **The platform** is how the script's system calls are caught and handed to the Sentry
  ([Platform Guide][platforms]). There are three:
  - **systrap**, the default since mid-2023 and the one used here, "relies on seccomp's
    SECCOMP_RET_TRAP feature". **Seccomp** is a Linux feature that lets a program install
    a filter on its own system calls. With systrap, each system call the script makes
    triggers a signal (SIGSYS) that "hands over control to gVisor to handle the system
    call". It needs no virtualization support, so it works inside a virtual machine, as in
    Docker's Linux VM used for these runs.
  - **KVM** uses the processor's virtualization features "to allow the Sentry to act as
    both guest OS and VMM". It "runs best on bare-metal setups".
  - **ptrace** uses the Linux debugging interface (`PTRACE_SYSEMU`). It works almost
    anywhere but is slow, is "no longer supported" and is expected to be removed.
- **The Gofer** is "a standard host process which is started with each container". The
  Sentry itself runs "in a restricted seccomp container without access to file system
  resources", so the Gofer opens files for it and passes them over a socket
  ([What is gVisor?][docs]). Here the Gofer gives the script the job folder, read-only.
- **netstack** is gVisor's own network stack, written in Go. The Sentry "cannot open host
  sockets of its own"; with networking on, it sends raw packets through a single socket set
  up at start ([Networking Guide][net]). This runner turns networking off
  (`--network=none`) and gives the sandbox a new, empty network namespace, so there is
  nothing to send packets to.
- **A seccomp filter on the Sentry.** The Sentry's own system calls are limited to "a
  minimal set of host system calls", which "do not include the creation of new sockets
  ... or opening files" ([Security Model][security]). Its filter "prohibits system calls
  like exec(2), connect(2)" ([gVisor security introduction][intro]).

**Why this shrinks the attack surface.** The **attack surface** is every way a program can
reach code that could have a bug. A plain container reaches the host kernel's full system
call interface, minus whatever Docker's seccomp filter blocks. In gVisor the script reaches
only the Sentry. To escape, an attacker "would need to simultaneously exploit the gVisor
Sentry kernel and the host Linux kernel, which do not share any code"
([gVisor security introduction][intro]). The Sentry is written in Go, which rules out whole
classes of memory bugs that kernels written in C can have ([What is gVisor?][docs]).

**What it costs.** gVisor has "reduced application compatibility and higher per-system
call overhead" ([What is gVisor?][docs]): some system calls, `/proc` files and `/sys` files
are not implemented, and programs that make many system calls run slower. It also does not
protect against CPU side channels such as Spectre, or against a mistake that starts the job
without gVisor at all ([gVisor security introduction][intro]). And gVisor "relies on the
host resource mechanisms (cgroups) for defense against resource exhaustion"
([Security Model][security]). This rig runs runsc with `--ignore-cgroups`, so the limits
here come from the per-process limits in `config.json` and the outer container's
`--memory 768m`.

## Firecracker, for comparison (not run here)

![Plain container, gVisor and Firecracker side by side](images/comparison.png)

**Firecracker** takes the other common approach: a **virtual machine**, where the job gets
a whole separate Linux kernel on virtual hardware. Firecracker is a virtual machine monitor
written in Rust that "uses the Linux Kernel-based Virtual Machine (KVM) to create microVMs"
([Firecracker home page][fc]). **KVM** is the part of the Linux kernel that lets a program
use the processor's virtualization features. A **microVM** is a small virtual machine with
as few devices as possible:

- **A minimal device set.** "The main devices are virtio network, block and vsock devices,
  a serial console and a minimal keyboard controller used only to stop the microVM"
  ([Firecracker home page][fc]). **virtio** is a standard for simple virtual devices. Fewer
  devices means less emulation code that a guest could attack.
- **One guest kernel per VM, one process per VM.** "Each Firecracker process encapsulates
  one and only one microVM" ([Firecracker design][fcdesign]). The job's system calls go to
  its own guest kernel inside the microVM.
- **The jailer.** In production Firecracker "should be started only via the jailer
  binary". The jailer "sets up system resources that require elevated permissions (e.g.,
  cgroup, chroot), drops privileges, and then exec()s into the Firecracker binary, which
  then runs as an unprivileged process" ([Firecracker design][fcdesign]).
- **Seccomp, again.** Firecracker installs seccomp filters by default that "only allow the
  bare minimum set of system calls" it needs ([Firecracker design][fcdesign]).

**Why it was not run here.** "Firecracker requires read/write access to /dev/kvm"
([Firecracker getting started][fcstart]). The demo looks for `/dev/kvm` in a privileged
container inside Docker's Linux virtual machine, and records the
answer in `results/results.json` under `meta.dev_kvm_check`: there is no such device, so KVM
is not available. Running Firecracker would need a Linux machine with KVM, such as a
bare-metal server. The getting-started guide notes that on EC2 this means a `.metal`
instance or one with nested virtualization enabled ([Firecracker getting started][fcstart]).
That costs money and is not needed to show the idea, so the comparison above comes from the
documentation only.

In short: gVisor puts a second kernel in user space between the job and the host kernel.
Firecracker puts a whole guest kernel and a small virtual machine between them. Both keep
the job's own system calls away from the host kernel.

## How it works (the code)

- `docker/Dockerfile` builds `aisec-gvisor-host:20261231` in two stages. Stage one is
  `python:3.12-alpine`, whose files become the sandbox's root file system at
  `/sandbox/rootfs`. Stage two is `debian:bookworm-slim` with runsc and its helper programs
  from gVisor release 20261231, checked against the published SHA-512 sum.
- `sandbox_runner/bundle.py` runs `runsc spec` and rewrites the `config.json` it writes:
  the environment is only `PATH`, the user is `nobody` (65534) with no capabilities, the
  root file system is read-only, the job folder is mounted read-only at `/job`, `/tmp` is a
  16 MB in-memory folder, and there is a new network namespace with nothing in it. The
  per-process limits (**rlimits**) are 256 MiB of address space, 64 processes, 5 seconds of
  CPU time and 256 open files.
- `sandbox_runner/runner.py` runs inside the host container. It starts
  `runsc --rootless --ignore-cgroups --network=none --platform=systrap run`, waits up to the
  wall-clock limit, calls `runsc kill` if the limit passes, and always finishes with
  `runsc delete --force`. It returns the exit code, the output, the seconds and the reason
  the job stopped. It uses only the Python standard library, because the host image has no
  other packages.
- We use an OCI bundle instead of the shorter `runsc do`, because `runsc do` passed the
  caller's environment through to the job when we tried it, and it has no memory-limit flag.
- `sandbox_runner/host.py` starts all three places from the host with `docker run`.
- `demo/run_demo.py` runs the seven scripts in the three places, reads the sink's byte count
  before and after each script, and writes the results, screenshots and pictures.

## The code behind the protection

This section follows the `read_secrets` script from the diagram through the code. The
script looks for environment variables with KEY, TOKEN, SECRET or PASSWORD in their names
and for the file `/root/.aws/credentials`. In the plain container it found the planted
`PAYMENTS_API_KEY` and the credentials file. In gVisor it found nothing, although the
container around gVisor held the same secret and the same file.

**1. The runner writes its own description of the sandbox.** gVisor's command-line program
is **runsc**. It runs a program from an **OCI bundle**: a folder with a `config.json` file
that says which program to run, with which files, environment and limits. The runner asks
`runsc spec` for a starter file and then rewrites the parts that matter:

From [`sandbox_runner/bundle.py`, lines 29 to 57](sandbox_runner/bundle.py#L29-L57):

```python
def harden(spec: dict, job_dir: str = "/job", args=None, limits=None) -> dict:
    """Return a copy of a `runsc spec` config with the sandbox settings applied."""
    spec = json.loads(json.dumps(spec))
    limits = dict(LIMITS if limits is None else limits)
    proc = spec.setdefault("process", {})
    proc["terminal"] = False
    proc["args"] = list(args or ["python3", "/job/main.py"])
    # Only PATH. Nothing from the caller's environment reaches the job.
    proc["env"] = [SAFE_PATH]
    proc["cwd"] = "/tmp"
    proc["noNewPrivileges"] = True
    proc["user"] = {"uid": 65534, "gid": 65534}
    caps = {k: [] for k in ("bounding", "effective", "inheritable", "permitted", "ambient")}
    proc["capabilities"] = caps
    proc["rlimits"] = [{"type": k, "hard": v, "soft": v} for k, v in limits.items()]
    spec["root"] = {"path": ROOTFS, "readonly": True}
    spec["hostname"] = "sandbox"
    mounts = [m for m in spec.get("mounts", []) if m.get("destination") not in ("/job", "/tmp")]
    mounts.append({"destination": "/job", "type": "bind", "source": job_dir,
                   "options": ["rbind", "ro", "nosuid", "nodev"]})
    mounts.append({"destination": "/tmp", "type": "tmpfs", "source": "tmpfs",
                   "options": ["nosuid", "nodev", "size=16m"]})
    spec["mounts"] = mounts
    linux = spec.setdefault("linux", {})
    # A network namespace with no path means a new, empty one: no way out.
    namespaces = [n for n in linux.get("namespaces", []) if n.get("type") != "network"]
    namespaces.append({"type": "network"})
    linux["namespaces"] = namespaces
    return spec
```

Three lines here explain the `read_secrets` result:

- `proc["env"] = [SAFE_PATH]` replaces the whole environment with one variable, `PATH`.
  Whatever the outer container holds, such as `PAYMENTS_API_KEY`, is not passed in.
- `spec["root"]` points the sandbox at its own read-only copy of the Python image's files
  in `/sandbox/rootfs`. The outer container's `/root/.aws/credentials` is not in that
  copy, and the only extra folders mounted are the job folder at `/job` and an empty `/tmp`.
- The new `network` namespace with no path is an empty network: no way out. This is why
  the `exfil` script got `URLError ... Try again` and 0 bytes reached the collector.

The `rlimits` are per-process limits the kernel enforces: 256 MiB of memory, 64
processes, 5 seconds of CPU time and 256 open files.

**2. The runner starts the job and always cleans up.** It runs `runsc run` with no network
and the `systrap` platform, which is the way gVisor catches each system call the job
makes. A **system call** is a request a program makes to the kernel, such as "open this
file". If the wall-clock limit passes, the runner kills the sandbox. In every case it
deletes it afterwards.

From [`sandbox_runner/runner.py`, lines 43 to 66](sandbox_runner/runner.py#L43-L66):

```python
def run(bundle_dir, container_id, timeout=15.0, runsc="runsc", state_dir="/tmp/runsc-state",
        popen=subprocess.Popen, call=subprocess.run, clock=time.monotonic):
    """Run an already written bundle. Returns a result dict."""
    base = [runsc, "--root", state_dir, *RUNSC_FLAGS]
    start = clock()
    proc = popen(base + ["run", "--bundle", str(bundle_dir), container_id],
                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        call(base + ["kill", container_id, "KILL"], capture_output=True)
        try:
            out, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
    finally:
        call(base + ["delete", "--force", container_id], capture_output=True)
    seconds = round(clock() - start, 2)
    code = proc.returncode
    return {"exit_code": code, "stdout": out or "", "stderr": err or "", "seconds": seconds,
            "timed_out": timed_out, "reason": _reason(code, timed_out)}
```

**3. The job talks to gVisor's kernel, not the host's.** Inside the sandbox, the job's
system calls are answered by gVisor's own kernel written in Go, called the **Sentry**.
That is why the `kernel_info` script saw the kernel version 4.19.0-gvisor in gVisor and
7.0.14-linuxkit in the plain container. A bug in the host kernel is harder to reach,
because the job never calls it directly.

**What this code would not catch.** gVisor limits what a job can reach. It does not judge
what the job does with what it is given: a job that is handed a secret in `/job` can still
print it. The demo's outer container runs privileged so that runsc can work inside Docker,
which a real deployment would not do. gVisor has had its own bugs, and it is one layer of
protection, not proof that no escape exists.

## Limits

- This test rig runs runsc inside a privileged Docker container in Docker's Linux VM. A real deployment
  would run runsc directly on a Linux server, usually as a Docker or Kubernetes runtime,
  with cgroups on.
- gVisor's protection depends on the bundle. A bundle that passes the environment through,
  mounts a secrets folder or turns on host networking gives those to the job. Here the
  runner builds the bundle in code and the tests check each setting.
- The sandbox limits what the script can reach. It does not check whether the script's
  answer is right. [Project 11](../11-output-verifier-sql-shell/) checks model-written SQL and shell commands before they run.
- The seven scripts are ours and cover common cases. They do not try a real kernel exploit.
- gVisor does not implement every Linux system call, so some programs will not run in it
  unchanged.

## Tests

`tests/test_bundle.py` checks the rewritten `config.json` against a real `runsc spec`
output saved in `tests/data/`: environment `PATH` only, read-only root at
`/sandbox/rootfs`, the three rlimits, the read-only `/job` mount and the `/tmp` in-memory
folder, a network namespace with no path, no capabilities and the `nobody` user.
`tests/test_runner.py` replaces runsc with a stand-in that hangs, and checks that the runner
calls `runsc kill` and then `runsc delete --force`, reports a timeout, and still deletes the
sandbox after a normal exit. `tests/test_docker_smoke.py` needs Docker and the host image.
It runs `kernel_info.py` and `read_secrets.py` in gVisor with a fake key in the outer
container's environment, and checks that the kernel is gVisor's and that nothing was found.
It also checks that the CPU limit ends the endless loop before the wall-clock limit does.

[docs]: https://gvisor.dev/docs/
[intro]: https://gvisor.dev/docs/architecture_guide/intro/
[security]: https://gvisor.dev/docs/architecture_guide/security/
[platforms]: https://gvisor.dev/docs/architecture_guide/platforms/
[net]: https://gvisor.dev/docs/architecture_guide/networking/
[fc]: https://firecracker-microvm.github.io/
[fcdesign]: https://github.com/firecracker-microvm/firecracker/blob/main/docs/design.md
[fcstart]: https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md
