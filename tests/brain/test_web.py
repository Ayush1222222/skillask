"""The local web server, over real sockets."""

from __future__ import annotations

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from brain_fakes import good, ollama

from router.engine import build_index
from skillask import brain, cli, web

REPO = Path(__file__).resolve().parents[2]
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def server(with_ollama, monkeypatch):
    monkeypatch.setenv("SKILLASK_REGISTRY", str(REPO / "registry/skills"))
    with web.Server(0) as running:
        thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        yield running
        running.shutdown()
        thread.join(5)


def call(server, method, path, body=None, headers=None, host=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=20)
    data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
    connection.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
    sent = {"Host": host or f"127.0.0.1:{server.server_port}", **(JSON if data is not None else {}), **(headers or {})}
    if data is not None:
        sent.setdefault("Content-Length", str(len(data)))
    for name, value in sent.items():
        if value is not None:
            connection.putheader(name, value)
    connection.endheaders(data)
    reply = connection.getresponse()
    text = reply.read()
    connection.close()
    return reply.status, reply.headers, text


def raw(server, data: bytes) -> bytes:
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=20) as s:
        s.sendall(data)
        parts = []
        while part := s.recv(65536):
            parts.append(part)
    return b"".join(parts)


# --------------------------------------------------------------------------- what it does


def test_think_asks_then_hands_over(server, with_ollama):
    request = "Make me a website for my bakery"
    status, _, text = call(server, "POST", "/api/think", {"request": request})
    got = json.loads(text)
    assert status == 200 and got["step"] == "ask" and got["round"] == 1 and "at the same moment" in got["questions"][0]["question"]
    assert not with_ollama.posts and len(got["questions"]) == 4  # the first questions are fixed, so nobody waits for a model
    assert got["model"] == {"provider": "ollama", "label": "Ollama", "model": "small:1b", "local": True}
    with_ollama.replies.append(ollama(good()))
    said = [{"question": "Who uses it?", "answer": "A"}, {"question": "And?", "answer": brain.YOU_DECIDE}]
    got = json.loads(call(server, "POST", "/api/think", {"request": request, "answers": said, "round": 1})[2])
    assert got["step"] == "go" and got["message"] == request + "\n\nMore about what I need:\n- Who uses it? A"
    assert got["assumptions"] == ["x"] and "x" not in got["message"].split()  # the model's own guesses aren't passed on


def test_think_without_a_model(server, with_ollama):
    with_ollama.lists.clear()
    status, _, text = call(server, "POST", "/api/think", {"request": "Write stock.py"})
    got = json.loads(text)
    assert status == 200 and got["step"] == "not_asked" and "Start Ollama" in got["reason"]
    assert got["message"] == "Write stock.py" and got["questions"] == [] and got["model"] is None


def test_think_with_a_failing_model(server, with_ollama):
    with_ollama.replies.append((500, {"error": "secret detail"}))
    got = json.loads(call(server, "POST", "/api/think", {"request": "x"})[2])
    assert got["step"] == "not_asked" and "secret detail" not in json.dumps(got)


def test_route_is_offline_and_leaves_no_trace(server, with_ollama, monkeypatch, tmp_path):
    assert build_index()["complete"]
    monkeypatch.setenv("SKILLASK_RERANKER", "ollama")
    monkeypatch.setenv("SKILLASK_EMBEDDINGS", "openai")
    monkeypatch.setenv("SKILLASK_LOG_PROMPTS", "1")
    monkeypatch.setenv("SKILLASK_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("OLLAMA_HOST", with_ollama.url)
    status, _, text = call(server, "POST", "/api/route", {"prompt": "Write a multi-stage Dockerfile that runs as non-root"})
    assert status == 200 and json.loads(text)["skill"] == "dockerfile-hardening"
    assert not with_ollama.seen and not (tmp_path / "logs").exists()
    scratch = Path(server.scratch.name)
    assert "multi-stage" not in "".join(p.read_text("utf-8") for p in scratch.glob("*.jsonl"))
    server.scratch.cleanup()
    assert not scratch.exists()


def test_health_and_models(server):
    assert json.loads(call(server, "GET", "/api/health")[2])["ok"] is True
    text = call(server, "GET", "/api/models")[2].decode()
    got = json.loads(text)
    assert got["ready"] and got["chosen"]["model"] == "small:1b" and got["found"] == [{"label": "Ollama", "models": ["small:1b"]}]
    assert "http" not in text


def test_models_never_shows_the_key_or_the_address(server, monkeypatch):
    for name, value in (("PROVIDER", "openai"), ("BASE_URL", "https://api.example.com/secret-path"), ("MODEL", "m"), ("API_KEY", "sk-secret")):
        monkeypatch.setenv(f"SKILLASK_{name}", value)
    text = call(server, "GET", "/api/models")[2].decode()
    assert json.loads(text)["chosen"]["local"] is False and "sk-secret" not in text and "secret-path" not in text


# --------------------------------------------------------------------------- the site


def test_the_site_is_served_with_security_headers(server):
    for path, kind in (("/", "text/html"), ("/app.js", "text/javascript"), ("/style.css", "text/css"), ("/logo.svg", "image/svg+xml")):
        status, headers, text = call(server, "GET", path)
        assert status == 200 and headers["Content-Type"].startswith(kind) and text
        policy = headers["Content-Security-Policy"]
        assert "script-src 'self';" in policy and "frame-ancestors 'none'" in policy and "connect-src 'self'" in policy
        assert headers["X-Content-Type-Options"] == "nosniff" and "Access-Control-Allow-Origin" not in headers and "Python" not in headers["Server"]
    status, headers, text = call(server, "HEAD", "/")
    assert status == 200 and int(headers["Content-Length"]) > 500 and text == b""


def test_the_page_runs_no_inline_code():
    page = (REPO / "site/index.html").read_text(encoding="utf-8")
    assert page.count("<script") == 1 and '<script src="app.js">' in page and " onclick" not in page


@pytest.mark.parametrize("path", [
    "/../README.md", "/..%2fREADME.md", "/%2e%2e/README.md", "/..\\README.md", "/fonts/../../README.md", "//etc/passwd", "/C:/Windows/win.ini", "/build/make.py",
    "/fonts/", "/.env", "/index.html/", "/index.html%00", "/INDEX.HTML", "/skillask-website.html", "/api/", "/api/nothing"])
def test_only_listed_files_exist(server, path):
    status, _, text = call(server, "GET", path)
    assert status == 404 and json.loads(text) == {"error": "not found"}


def test_links_are_not_followed(tmp_path):
    (tmp_path / "secret").write_text("x")
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("ok")
    try:
        (site / "logo.svg").symlink_to(tmp_path / "secret")
    except OSError:
        pytest.skip("this account can't make links")
    assert set(web.site_files(site)) == {"/", "/index.html"}


# --------------------------------------------------------------------------- who may call


@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "127.0.0.1", "127.0.0.1:1", "127.0.0.1.evil.example:{port}", "localhost.evil.example:{port}", ""])
@pytest.mark.parametrize("method, path", [("GET", "/"), ("GET", "/api/models"), ("POST", "/api/think")])
def test_other_names_for_this_computer_are_refused(server, with_ollama, method, path, host):
    status, _, _ = call(server, method, path, {"request": "x"} if method == "POST" else None, host=host.format(port=server.server_port) or " ")
    assert status == 403 and not with_ollama.posts


def test_missing_or_double_host_is_refused(server):
    good_host = f"Host: 127.0.0.1:{server.server_port}\r\n".encode()
    for hosts in (b"", good_host * 2, good_host + b"Host: evil.example\r\n"):
        assert b" 403 " in raw(server, b"GET / HTTP/1.1\r\n" + hosts + b"\r\n").splitlines()[0]


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:1"}, {"Origin": "http://localhost"},
                                     {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}])
def test_other_sites_are_refused(server, with_ollama, headers):
    assert call(server, "POST", "/api/think", {"request": "x"}, headers)[0] == 403
    assert call(server, "GET", "/api/models", None, headers)[0] == 403
    assert not with_ollama.posts


def test_the_own_page_is_allowed(server):
    for name in ("127.0.0.1", "localhost"):
        host = f"{name}:{server.server_port}"
        assert call(server, "GET", "/api/health", None, {"Origin": f"http://{host}", "Sec-Fetch-Site": "same-origin"}, host=host)[0] == 200


def test_no_permission_for_other_sites_is_ever_given(server):
    status, headers, _ = call(server, "OPTIONS", "/api/think", None, {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert status >= 400 and not [h for h in headers if h.lower().startswith("access-control")]


# --------------------------------------------------------------------------- what may be sent


@pytest.mark.parametrize("extra", ["base_url", "url", "key", "api_key", "model", "provider", "files", "skills", "taste", "cwd", "path", "state"])
def test_a_page_cannot_set_the_model_address_key_or_files(server, with_ollama, extra):
    assert call(server, "POST", "/api/think", {"request": "x", extra: "http://169.254.169.254/"})[0] == 400
    assert call(server, "POST", "/api/route", {"prompt": "x", extra: "C:/"})[0] == 400
    assert not with_ollama.posts


@pytest.mark.parametrize("body, code", [
    ({}, 400), ({"request": ""}, 400), ({"request": 5}, 400), ({"request": "x" * 8001}, 413), ([], 400), (b"nope", 400), (b"[" * 5000, 400), (b"\xff\xfe", 400),
    ({"request": "x", "round": -1}, 400), ({"request": "x", "round": True}, 400), ({"request": "x", "round": 99}, 400), ({"request": "x", "answers": "a"}, 400),
    ({"request": "x", "answers": [5]}, 400), ({"request": "x", "answers": [{"question": "q"}]}, 400),
    ({"request": "x", "answers": [{"question": "q", "answer": "a", "more": 1}]}, 400), ({"request": "x", "answers": [{"question": "q", "answer": "a"}] * 9}, 400),
    ({"request": "x", "answers": [{"question": "q", "answer": "a" * 1001}]}, 413)])
def test_bad_input_is_refused(server, with_ollama, body, code):
    status, _, text = call(server, "POST", "/api/think", body)
    assert status == code and "error" in json.loads(text) and b"Traceback" not in text and not with_ollama.posts


@pytest.mark.parametrize("kind", [None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data", "application/jsonp"])
def test_only_json_is_accepted(server, kind):
    assert call(server, "POST", "/api/think", {"request": "x"}, {"Content-Type": kind})[0] == 415


def test_body_size_rules(server):
    start = f"POST /api/think HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nContent-Type: application/json\r\n".encode()
    for more, code in ((b"Content-Length: 70000\r\n", b"413"), (b"Content-Length: 99999999999999999999\r\n", b"413"), (b"", b"411"), (b"Content-Length: -1\r\n", b"411"),
                       (b"Transfer-Encoding: chunked\r\n", b"411"), (b"Content-Length: 2\r\nContent-Length: 3\r\n", b"411")):
        assert raw(server, start + more + b"\r\n").split()[1] == code, more


def test_wrong_methods(server):
    assert call(server, "GET", "/api/think")[0] == 405
    assert call(server, "POST", "/api/health", {})[0] == 405
    assert call(server, "POST", "/", {})[0] == 405
    assert call(server, "PUT", "/api/think", {})[0] == 501


def test_a_slow_sender_is_dropped(server, monkeypatch):
    monkeypatch.setattr(web, "READ_TIMEOUT", 0.3)
    monkeypatch.setattr(web.Handler, "timeout", 0.3)
    started = time.monotonic()
    raw(server, f"POST /api/think HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n{{".encode())
    assert time.monotonic() - started < 5


def test_errors_show_no_details(server, monkeypatch, capsys):
    monkeypatch.setattr(brain, "think", lambda *_: 1 / 0)
    status, _, text = call(server, "POST", "/api/think", {"request": "PRIVATE WORDS"})
    assert status == 500 and json.loads(text) == {"error": "something went wrong"}
    printed = "".join(capsys.readouterr())
    assert "ZeroDivisionError" in printed and "PRIVATE" not in printed and "Traceback" not in printed


def test_nothing_is_printed_for_normal_requests(server, with_ollama, capsys):
    with_ollama.replies.append(ollama(good("Who?")))
    call(server, "POST", "/api/think", {"request": "PRIVATE WORDS"})
    assert "".join(capsys.readouterr()) == ""


# --------------------------------------------------------------------------- load and lifetime


def test_too_many_at_once_get_429(server, with_ollama):
    release, inside = threading.Event(), threading.Semaphore(0)

    def slow(handler):
        inside.release()
        release.wait(20)
        text = json.dumps(ollama(good())[1]).encode()
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(text)))
        handler.end_headers()
        handler.wfile.write(text)

    with_ollama.replies += [slow] * web.THINKING + [ollama(good())]
    results = []
    threads = [threading.Thread(target=lambda: results.append(call(server, "POST", "/api/think", {"request": "x"})[0])) for _ in range(web.THINKING)]
    for t in threads:
        t.start()
    for _ in threads:
        assert inside.acquire(timeout=20)
    assert call(server, "POST", "/api/think", {"request": "x"})[0] == 429
    assert call(server, "GET", "/api/health")[0] == 200
    release.set()
    for t in threads:
        t.join(20)
    assert results == [200] * web.THINKING and call(server, "POST", "/api/think", {"request": "x"})[0] == 200


def test_the_model_stops_when_the_caller_hangs_up(server, with_ollama):
    started, ended = threading.Event(), threading.Event()

    def endless(handler):
        started.set()
        handler.send_response(200)
        handler.send_header("Content-Length", "100000")
        handler.end_headers()
        try:
            for _ in range(400):
                handler.wfile.write(b" ")
                time.sleep(0.05)
        except OSError:
            ended.set()

    with_ollama.replies.append(endless)
    body = b'{"request": "x"}'
    s = socket.create_connection(("127.0.0.1", server.server_port), timeout=20)
    s.sendall(f"POST /api/think HTTP/1.1\r\nHost: 127.0.0.1:{server.server_port}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
    assert started.wait(10)
    s.close()
    assert ended.wait(10)


def test_it_only_listens_on_this_computer(server):
    assert server.server_address[0] == "127.0.0.1"


def test_a_port_in_use_is_a_plain_error(server, capsys):
    assert cli.main(["serve", "--port", str(server.server_port)]) == 1
    shown = capsys.readouterr().err
    assert shown.startswith("skillask: ") and "Traceback" not in shown


@pytest.mark.skipif(os.name == "nt", reason="Windows has no gentle way to end another process")
def test_it_ends_cleanly_when_told_to(tmp_path):
    env = {**os.environ, "SKILLASK_HOME": str(tmp_path), "SKILLASK_PROVIDER": "anthropic", "TMPDIR": str(tmp_path)}
    running = subprocess.Popen([sys.executable, "-c", "import sys; from skillask.cli import main; sys.exit(main(['serve', '--port', '0']))"],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    assert "http://127.0.0.1:" in running.stdout.readline()
    assert any("No model yet" in running.stdout.readline() for _ in range(3))
    time.sleep(0.5)
    running.send_signal(signal.SIGTERM)
    rest = running.communicate(timeout=20)[0]
    assert running.returncode == 0 and "Stopped." in rest and not list(tmp_path.glob("skillask-web-*"))


# --------------------------------------------------------------------------- the thinking steps of the page


def _said(value) -> dict:
    return ollama(json.dumps(value))


def test_a_talk_goes_from_request_to_skill_and_the_state_stays_here(server, with_ollama):
    decisions = [{"decision": d, "said": ""} for d in ("What fair means", "Someone moves out", "Who edits amounts", "Which bills count", "Long visits by guests")]
    with_ollama.replies += [_said({"size": "new", "language": "English", "thing": "A rent calculator.", "decisions": decisions, "search": ["fair division"]}),
                            _said({"opened": "", "question": "By room or equal?", "options": ["Room", "Equal", "Income"]})]
    status, _, text = call(server, "POST", "/api/talk", {"request": "split the rent fairly"})
    got = json.loads(text)
    assert status == 200 and got["state"]["ask"]["question"] == "By room or equal?" and got["state"]["confidence"] == 0 and "call" not in got["state"]
    with_ollama.replies.append(_said({"opened": "", "question": "Who pays after a move?", "options": ["The others", "Landlord", "Nobody"]}))
    got = json.loads(call(server, "POST", "/api/talk", {"id": got["id"], "answer": "Income"})[2])
    assert got["state"]["confidence"] == 0.33
    with_ollama.replies += [_said({"need": "x", "pick": 0, "why": "None.", "fit": "none"}), _said({"name": "Fair rent", "about": "Split rent.", "must": ["By income."], "steps": ["Start there."], "mistakes": [], "checks": []})]
    got = json.loads(call(server, "POST", "/api/talk", {"id": got["id"], "do": "enough"})[2])
    assert got["state"]["phase"] == "done" and got["state"]["skill"]["how"] == "construct"
    assert call(server, "POST", "/api/talk", {"id": got["id"], "answer": "late"})[0] == 400


@pytest.mark.parametrize(("body", "code"), [({"id": "nope", "answer": "x"}, 404), ({"request": " "}, 400), ({"request": "x", "state": {}}, 400), ([], 400)])
def test_a_talk_refuses_what_a_page_should_not_send(server, body, code):
    assert call(server, "POST", "/api/talk", body)[0] == code


def test_the_page_can_run_only_the_named_steps(server):
    got = json.loads(call(server, "POST", "/api/run", {"name": "look", "given": ["e commerce website"]})[2])["got"]
    assert got[0]["id"] == "online-shop"
    for body in ({"name": "__import__", "given": ["os"]}, {"name": "begin", "given": ["x"]}, {"name": "look", "given": "x"}, {"name": "message", "given": [1]}, {"name": "skill", "given": []}):
        assert call(server, "POST", "/api/run", body)[0] == 400
    assert json.loads(call(server, "POST", "/api/run", {"name": "skill", "given": ["https://evil.example/x"]})[2])["got"] == {"problem": "GitHub could not be reached"}


def test_the_app_is_served_and_the_website_is_not(server):
    assert b'id="qwen"' in call(server, "GET", "/")[2] and call(server, "GET", "/app.js")[0] == 200
    assert call(server, "GET", "/library/")[0] == 404 and b"install" not in call(server, "GET", "/")[2].lower()
