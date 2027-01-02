# Shadow AI detector

## What problem this solves

**Shadow AI** means employees using AI services that the company has not approved. A
typical case is someone pasting a customer contract into a chatbot or calling a model
API from a script with a personal key. The company has no contract with that provider,
does not know what data left, and cannot delete it later.

Most companies send their web traffic through a **proxy**: a server that makes web
requests on behalf of the machines inside the network. The proxy writes a **log**, a text
file with one line per request: when it happened, which machine asked, which site it went
to and how many bytes moved. So the evidence of shadow AI is usually already there. It is
just buried among thousands of ordinary lines.

This project reads a real proxy log and reports which machines called AI services that
are not on the approved list, which services, how often, and when.

One detail shapes everything here. For an HTTPS request the machine first asks the proxy
to open a tunnel with a **CONNECT** request, such as `CONNECT api.openai.com:443`. After
that the traffic is encrypted, so the proxy never sees the page address or the content.
The log only holds the host name, the byte counts and the timing. The detector works from
the host name.

## Step-by-step diagram

One machine's real requests from the recorded proxy log, step by step: a made-up sales
team machine called the Gemini API three times. The diagram shows a real log line, what
the simple search found, the detector's running count for each request, and the final
finding.

Click the picture to open the step-by-step diagram.

<a href="https://mortezakiadi.github.io/AI-Security/docs/07-shadow-ai-detector/"><img src="images/diagram.png" width="320" alt="One machine's real proxy log lines: the search for openai or chatgpt misses Gemini, and the detector counts 3 requests and 21814 bytes to a high finding"></a>

**[Click through this case step by step](https://mortezakiadi.github.io/AI-Security/docs/07-shadow-ai-detector/)**: an interactive diagram that shows one icon and its explanation each time you press Next.

## Architecture

![Architecture of the capture and the detector](images/architecture.png)

## How to run it

From the repo root, with Docker running:

1. `.venv/bin/python -m pytest projects/07-shadow-ai-detector -q` runs the tests. The
   Docker test starts squid and one container, and is skipped when Docker is not running.
2. `.venv/bin/python projects/07-shadow-ai-detector/demo/run_demo.py` captures new
   traffic and analyses it. It needs internet access.
3. `.venv/bin/python scripts/render_results.py projects/07-shadow-ai-detector` copies
   the numbers into this README.

No model is needed for this project.

## The real run

All the traffic in the log was made by our own containers:

- **squid** is a widely used open-source proxy. The demo runs it from the `ubuntu/squid`
  image on a private Docker network, `172.31.77.0/24`, with the settings in
  `docker/squid.conf`. It writes its log in squid's own format to a mounted folder.
- Six `python:3.12-alpine` containers stand in for six machines of a made-up company:
  `laptop-ana` (marketing), `laptop-ben` (sales), `laptop-chen` (engineering),
  `laptop-dev` (data science), `laptop-eve` (finance) and `build-server`. Each has a
  fixed address on the network. `data/clients.yaml` lists what each one requests. We
  wrote that plan ourselves.
- Each container runs `docker/client.py`, which makes its requests through squid.
  No request carries a key. So the AI services answered with an error such as 401
  (not signed in), 403 or 404, no account was used, and nothing was billed. The answers
  each container got are saved in `results/results.json`.
- The machines called the company's approved service, Amazon Bedrock in `us-east-1`,
  nine AI services that are not approved (OpenAI, Anthropic, Google Gemini, Mistral,
  Groq, OpenRouter, Cohere, DeepSeek and Hugging Face), and ordinary sites (Wikipedia,
  GitHub and PyPI).
- `laptop-eve` and `build-server` only used the approved service and ordinary sites.
- `laptop-chen` also fetched `http://pypi.org/simple/openai/` without HTTPS. That is a
  download page for the OpenAI Python library. It is ordinary developer traffic, and it
  is the one line in the log where a full address is visible.
- The old Hugging Face inference host name no longer resolves, so squid could not open
  those tunnels and logged an error with 0 bytes. The attempts are still in the log, and
  an attempt is what a security team wants to know about.

When the containers finish, the demo stops squid, removes the containers and the
network, and keeps the log as `results/access.log`. The log holds only the containers'
private addresses and the public addresses of the sites they reached.

The same log is then read three ways:

- **No detector:** nobody reads the log, which is the usual case.
- **A naive grep:** search the log for the words `openai` or `chatgpt`.
- **The detector** in `shadow_ai/`.

Without a detector and with the grep, yellow lines are real AI calls the grep found and
the red line is its false alert:

The detector's report on the same log:

<table>
<tr>
<td width="50%" valign="top"><a href="images/screenshot-before.png"><img src="images/screenshot-before.png" width="400" alt="Console of the log with no detector and the grep"></a><br><sub>Console of the log with no detector and the grep</sub></td>
<td width="50%" valign="top"><a href="images/screenshot-after.png"><img src="images/screenshot-after.png" width="400" alt="Console of the detector's report"></a><br><sub>Console of the detector's report</sub></td>
</tr>
</table>

![Bar chart of the results](images/chart.png)

<!-- RESULTS:START -->

| What we measured | No detector | grep for openai or chatgpt | Shadow AI detector |
|---|---|---|---|
| Unapproved AI services found (of 9) | 0 | 1 | 9 |
| Machines using them found (of 4) | 0 | 1 | 4 |
| Alerts raised | 0 | 5 | 9 |
| False alerts on approved or normal traffic | 0 | 1 | 0 |
| Approved Bedrock requests reported (of 8) | 0 | 0 | 0 |

**Result:** On a real squid log of 38 requests from 6 containers, no detector raised 0 alerts, a grep for 'openai' or 'chatgpt' found 1 of 9 unapproved AI services with 1 false alert, and the detector found 9 of 9 on 4 of 4 machines with 0 false alerts.

<sub>temperature 0, seed 7, run on 2027-01-01T05:26:04+00:00, command `python projects/07-shadow-ai-detector/demo/run_demo.py`.</sub>

<!-- RESULTS:END -->

What the numbers show:

- The grep only knows one vendor's name, so it found the OpenAI API and missed the other
  eight services. Four of its five matches were `laptop-ana`'s OpenAI calls. The fifth
  was the PyPI library page, which is not an AI service at all.
- The grep also missed Groq completely, even though Groq's address contains
  `/openai/v1/models`. That path is inside the encrypted tunnel, so it never reaches the
  log.
- The detector found all 9 unapproved services on all 4 machines that used them. It
  raised one alert per machine and service, 9 in total, and none for `laptop-eve` or
  `build-server`.
- The 8 requests to the approved Bedrock endpoint were counted and not reported.

## How it works

`shadow_ai/parse.py` reads squid's native log format. Each line has the time, how long
the request took, the client address, squid's result and the HTTP status, the bytes sent
to the client, the method, and the address. For CONNECT the address is `host:port`.

`shadow_ai/catalog.py` holds a **catalogue**: a list of 21 AI services, each with its
vendor, a category (model API, chat app or inference API) and its host names. A name like
`openai.com` also matches any name that ends in `.openai.com`. A name with `*`, such as
`bedrock-runtime.*.amazonaws.com`, matches any region. The approved list,
`data/approved.yaml`, works the same way and names exactly one host.

`shadow_ai/detect.py` looks up each line's host in the catalogue. Ordinary hosts and
approved hosts are counted and skipped. Every other AI host is added to a **finding**
for that client address and service, which keeps the number of requests, the bytes, and
the first and last time seen. A finding with 3 or more requests is marked high, the
rest medium. The same file holds the naive grep used for comparison.

`shadow_ai/report.py` turns findings into rows with the machine name from the inventory
in `data/clients.yaml`.

`shadow_ai/capture.py` starts squid and the machine containers, waits for them, stops
squid and removes everything. It is used by the demo and by the Docker test.

## The code behind the protection

This section follows the Gemini requests from the diagram through the code. During the
run the container named `laptop-ben` (a made-up sales team machine at 172.31.77.12) called
the Gemini API three times through the company proxy.

**1. The proxy writes one line per request.** **Squid** is the proxy program. For an HTTPS
request the machine first asks the proxy to open a tunnel to a host, with the method
`CONNECT`. Everything after that is encrypted, so the host name is all the proxy sees. One
of laptop-ben's lines:

```
1798781141.903    219 172.31.77.12 TCP_TUNNEL/200 7272 CONNECT generativelanguage.googleapis.com:443 - HIER_DIRECT/172.217.114.4 -
```

**2. The parser splits a line into fields.** For a `CONNECT` line the host and port come
from the text after the method:

From [`shadow_ai/parse.py`, lines 29 to 46](shadow_ai/parse.py#L29-L46):

```python
def parse_line(line: str):
    parts = line.split()
    if len(parts) < 7:
        return None
    try:
        t, elapsed, client, code, size, method, url = parts[:7]
        action, _, status = code.partition("/")
        if method == "CONNECT":
            host, _, port = url.rpartition(":")
            port = int(port or 443)
        else:
            u = urlsplit(url)
            host = u.hostname or ""
            port = u.port or (443 if u.scheme == "https" else 80)
        return Entry(float(t), int(elapsed), client, action, int(status or 0), int(size), method,
                     host.lower(), port, url, line.rstrip("\n"))
    except ValueError:
        return None
```

For the line above it gives client `172.31.77.12`, 7272 bytes and host
`generativelanguage.googleapis.com`.

**3. The detector looks the host up in a catalogue of AI services.** The catalogue is a
list in code: vendor, product, kind of service and host names. This is the Gemini entry:

From [`shadow_ai/catalog.py`, lines 26 to 26](shadow_ai/catalog.py#L26-L26):

```python
    Service("Google", "Gemini API", "model API", ("generativelanguage.googleapis.com",)),
```

A host that is not in the catalogue is ordinary traffic. A host that matches the approved
list in [`data/approved.yaml`](data/approved.yaml) is allowed AI use and raises nothing.
Everything else is added to one **finding** per machine and service, which counts the
requests and bytes and keeps the first and last time seen:

From [`shadow_ai/detect.py`, lines 33 to 53](shadow_ai/detect.py#L33-L53):

```python
    found, stats = {}, {"entries": len(entries), "approved_ai": 0, "not_ai": 0, "unapproved_ai": 0}
    for e in entries:
        svc = cat.lookup(e.host, catalog)
        if svc is None:
            stats["not_ai"] += 1
            continue
        if cat.is_approved(e.host, approved):
            stats["approved_ai"] += 1
            continue
        stats["unapproved_ai"] += 1
        key = (e.client, svc.product)
        f = found.get(key)
        if f is None:
            f = found[key] = Finding(e.client, svc.vendor, svc.product, svc.category, first_seen=e.time)
        f.hosts.add(e.host)
        f.requests += 1
        f.bytes += e.bytes
        f.first_seen = min(f.first_seen, e.time)
        f.last_seen = max(f.last_seen, e.time)
    findings = sorted(found.values(), key=lambda f: (f.client, f.vendor, f.product))
    return findings, stats
```

laptop-ben's three Gemini lines carried 7272, 7272 and 7270 bytes. After the third line
the finding held 3 requests and 21814 bytes.

**4. Severity depends on how often the service was used.**

From [`shadow_ai/detect.py`, lines 22 to 24](shadow_ai/detect.py#L22-L24):

```python
    @property
    def severity(self):
        return "high" if self.requests >= 3 else "medium"
```

Three requests is at the limit, so the Gemini finding for laptop-ben is high. The report
then adds the machine name for the IP address from the inventory in
[`data/clients.yaml`](data/clients.yaml).

**5. Why the simple search missed it.** The baseline search only looks for the words in
its pattern:

From [`shadow_ai/detect.py`, lines 56 to 59](shadow_ai/detect.py#L56-L59):

```python
def naive_grep(lines, pattern=r"openai|chatgpt"):
    """The baseline: every log line that contains one of the words."""
    rx = re.compile(pattern, re.I)
    return [x for x in lines if rx.search(x)]
```

`generativelanguage.googleapis.com` contains neither word, so the search never saw Gemini.
It also raised a false alert on a request for the `openai` Python package page on
pypi.org. The detector found all 9 unapproved services with 0 false alerts.

**What this code would not catch.** It only knows the services in its catalogue, so a new
AI service is invisible until someone adds it. It only sees traffic that goes through the
proxy: a phone on a home network, or a machine that ignores the proxy setting, leaves no
line. Because HTTPS hides everything after the host name, it cannot tell what was sent, only
that a connection was made and how many bytes moved.

## Limits

- The detector only knows the services in its catalogue. A new provider, or a company's
  own AI tool on a general cloud host, will not be found until someone adds it.
- It sees host names only. It cannot tell a harmless call from one that uploaded a
  customer file, though the byte counts give a hint.
- Traffic that skips the proxy is invisible: a phone on mobile data, a home network, or
  a VPN to somewhere else.
- A client address is not a person. On a real network, addresses change, and the report
  needs the DHCP records of the time to name the machine.
- The severity rule is a simple count. A real team would weigh the data category and the
  user's role too.
- Our traffic is small and planned. A real proxy log has millions of lines and many
  unknown hosts.

## Tests

`tests/test_shadow_ai.py` needs neither Docker nor a network. It checks parsing of a
CONNECT line, a plain HTTP line, a failed tunnel and junk lines; catalogue matches for
eight hosts, including wildcard ones; that look-alikes such as `notopenai.com` and
`openai.com.evil.test` are not matched; that the approved list is exact to the region;
the grouping, byte counts, first and last seen and severity of findings; what the naive
grep does and does not catch; the machine names in the report; and that the committed log
only holds addresses from the demo network.

`tests/test_docker_smoke.py` starts the real squid and one container, makes two requests
and checks that both appear in the log and only the OpenAI one is reported. It is skipped
when Docker is not running.
