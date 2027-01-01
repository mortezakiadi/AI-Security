from pathlib import Path

import pytest
import yaml

from shadow_ai import catalog, detect, parse, report

DATA = Path(__file__).resolve().parents[1] / "data"
APPROVED = catalog.load_approved(DATA / "approved.yaml")

CONNECT = ("1798778774.428    181 172.31.77.11 TCP_TUNNEL/200 6765 CONNECT api.openai.com:443 - "
           "HIER_DIRECT/162.159.140.245 -")
GET = ("1798778776.927     59 172.31.77.13 TCP_MISS/403 1144 GET http://pypi.org/simple/openai/ - "
       "HIER_DIRECT/151.101.64.223 text/plain")
FAILED = "1798778775.753     59 172.31.77.14 TCP_TUNNEL/503 0 CONNECT api-inference.huggingface.co:443 - HIER_NONE/- -"


def line(client, host, t=1798778774.0, size=5000):
    return f"{t:.3f}    100 {client} TCP_TUNNEL/200 {size} CONNECT {host}:443 - HIER_DIRECT/1.2.3.4 -"


def test_parse_connect_line():
    e = parse.parse_line(CONNECT)
    assert (e.client, e.method, e.host, e.port, e.action, e.status, e.bytes) == (
        "172.31.77.11", "CONNECT", "api.openai.com", 443, "TCP_TUNNEL", 200, 6765)
    assert e.elapsed_ms == 181 and e.time == pytest.approx(1798778774.428)


def test_parse_plain_http_line():
    e = parse.parse_line(GET)
    assert (e.method, e.host, e.port, e.status) == ("GET", "pypi.org", 80, 403)
    assert e.url == "http://pypi.org/simple/openai/"


def test_parse_failed_tunnel_and_junk():
    e = parse.parse_line(FAILED)
    assert e.status == 503 and e.bytes == 0 and e.host == "api-inference.huggingface.co"
    assert parse.parse_line("not a squid line") is None
    assert len(parse.parse("\n".join([CONNECT, "", "garbage here", GET]))) == 2


@pytest.mark.parametrize("host,product", [
    ("api.openai.com", "OpenAI API"),
    ("chatgpt.com", "ChatGPT"),
    ("API.Anthropic.com", "Anthropic API"),
    ("generativelanguage.googleapis.com", "Gemini API"),
    ("openrouter.ai", "OpenRouter"),
    ("api-inference.huggingface.co", "Inference API"),
    ("bedrock-runtime.eu-west-1.amazonaws.com", "Bedrock runtime"),
    ("myco.openai.azure.com", "Azure OpenAI"),
])
def test_catalogue_matches(host, product):
    assert catalog.lookup(host).product == product


@pytest.mark.parametrize("host", ["github.com", "pypi.org", "en.wikipedia.org", "notopenai.com",
                                  "openai.com.evil.test", "s3.us-east-1.amazonaws.com"])
def test_catalogue_leaves_other_hosts_alone(host):
    assert catalog.lookup(host) is None


def test_approved_list_is_exact_to_the_region():
    assert catalog.is_approved("bedrock-runtime.us-east-1.amazonaws.com", APPROVED)
    assert not catalog.is_approved("bedrock-runtime.eu-west-1.amazonaws.com", APPROVED)


def test_detect_skips_approved_and_groups_per_client_and_service():
    lines = [line("172.31.77.11", "api.openai.com", 1.0, 100), line("172.31.77.11", "api.openai.com", 5.0, 200),
             line("172.31.77.11", "api.openai.com", 3.0, 300), line("172.31.77.12", "api.openai.com", 2.0),
             line("172.31.77.15", "bedrock-runtime.us-east-1.amazonaws.com"),
             line("172.31.77.16", "bedrock-runtime.eu-west-1.amazonaws.com"),
             line("172.31.77.15", "github.com")]
    findings, stats = detect.detect(parse.parse("\n".join(lines)), APPROVED)
    assert stats == {"entries": 7, "approved_ai": 1, "not_ai": 1, "unapproved_ai": 5}
    assert [(f.client, f.product, f.requests) for f in findings] == [
        ("172.31.77.11", "OpenAI API", 3), ("172.31.77.12", "OpenAI API", 1),
        ("172.31.77.16", "Bedrock runtime", 1)]
    ana = findings[0]
    assert (ana.bytes, ana.first_seen, ana.last_seen, ana.severity) == (600, 1.0, 5.0, "high")
    assert findings[1].severity == "medium"


def test_naive_grep_misses_other_vendors_and_hits_a_package_download():
    lines = [CONNECT, GET, line("172.31.77.13", "api.mistral.ai")]
    assert detect.naive_grep(lines) == [CONNECT, GET]


def test_report_names_machines_from_inventory():
    clients = yaml.safe_load((DATA / "clients.yaml").read_text())
    findings, _ = detect.detect(parse.parse(CONNECT), APPROVED)
    rows = report.rows(findings, clients)
    assert rows[0]["machine"] == "laptop-ana" and rows[0]["service"] == "OpenAI API"
    assert report.by_client(rows) == {"laptop-ana": {"client": "172.31.77.11", "services": ["OpenAI API"],
                                                     "requests": 1}}


def test_committed_log_holds_only_demo_network_clients():
    log = Path(__file__).resolve().parents[1] / "results" / "access.log"
    if not log.exists():
        pytest.skip("run the demo first")
    entries = parse.parse(log.read_text())
    assert entries and all(e.client.startswith("172.31.77.") for e in entries)
