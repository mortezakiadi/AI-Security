import pytest

from shadow_ai import capture, catalog, detect, parse


@pytest.mark.docker
def test_one_container_through_real_squid(tmp_path):
    clients = {"smoke-client": {"ip": "172.31.77.60", "requests": [["https://api.openai.com/v1/models", 1],
                                                                   ["https://github.com/", 1]]}}
    text, replies = capture.run(clients, tmp_path / "logs")
    entries = parse.parse(text)
    assert {e.host for e in entries} == {"api.openai.com", "github.com"}
    assert all(e.client == "172.31.77.60" and e.method == "CONNECT" for e in entries)
    assert replies["smoke-client"][0]["status"] == 401  # no key was sent
    findings, _ = detect.detect(entries, [])
    assert [f.product for f in findings] == ["OpenAI API"]
    assert catalog.lookup("github.com") is None
