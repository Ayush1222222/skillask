"""Qwen inside the app: which chip it uses, how it is downloaded, and what the pages are told. No model runs here."""

from __future__ import annotations

import hashlib
import http.server
import json
import threading
import time
import urllib.request

import pytest

from skillask import engine as e
from skillask import web

DATA = bytes(range(256)) * 12_000  # 3 MB


def test_it_picks_a_dedicated_chip_and_never_a_small_built_in_one():
    both = "Available devices:\n  Vulkan0: Intel(R) UHD Graphics (8100 MiB, 7300 MiB free)\n  Vulkan1: NVIDIA GeForce RTX 4050 Laptop GPU (6141 MiB, 5500 MiB free)\n"
    assert e.pick_device(both) == ("Vulkan1", "NVIDIA GeForce RTX 4050 Laptop GPU")
    for listed in ("", "  Vulkan0: Intel(R) UHD Graphics (8100 MiB, 7300 MiB free)\n", "  Vulkan0: AMD Radeon(TM) Graphics (9000 MiB, 8000 MiB free)\n", "  Vulkan0: NVIDIA GeForce MX150 (2048 MiB, 2000 MiB free)\n"):
        assert e.pick_device(listed) == ("none", "the processor")


class _Files(http.server.BaseHTTPRequestHandler):
    asked: list[str] = []
    data, cut = DATA, 0

    def do_GET(self):
        start = int(self.headers["Range"].split("=")[1].rstrip("-"))
        type(self).asked.append(self.headers["Range"])
        body = self.data[start:]
        self.send_response(206)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.cut:
            body, type(self).cut = body[: self.cut], 0
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@pytest.fixture
def files(monkeypatch):
    _Files.asked, _Files.data, _Files.cut = [], DATA, 0
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(e, "URL", f"http://127.0.0.1:{server.server_port}/qwen")
    monkeypatch.setattr(e, "SIZE", len(DATA))
    monkeypatch.setattr(e, "SHA256", hashlib.sha256(DATA).hexdigest())
    yield _Files
    server.shutdown()
    server.server_close()


def _engine(tmp_path):
    got = e.Engine(program=tmp_path / "nothing.exe", places=[tmp_path / "beside", tmp_path / "own"])
    got.wake = lambda: None
    return got


def test_a_download_that_was_cut_off_goes_on_where_it_stopped(tmp_path, files):
    files.cut = 1_000_000
    engine = _engine(tmp_path)
    assert engine.state()["step"] == "missing"
    engine._load()
    assert engine.problem == "" and engine.step == "resting"
    assert engine.model().read_bytes() == DATA
    assert files.asked[0] == "bytes=0-" and len(files.asked) == 2 and 0 < int(files.asked[1][6:-1]) <= 1_000_000


def test_a_damaged_download_is_thrown_away(tmp_path, files):
    files.data = b"x" * len(DATA)
    engine = _engine(tmp_path)
    engine._load()
    assert engine.model() is None and engine.step == "missing" and "damaged" in engine.problem
    assert not list((tmp_path / "own").iterdir())


def test_a_paused_download_keeps_what_it_has(tmp_path, files):
    engine = _engine(tmp_path)
    (tmp_path / "own").mkdir()
    (tmp_path / "own" / e.FILE).with_suffix(".part").write_bytes(DATA[:500_000])
    engine.stop_loading.set()
    engine._load()
    assert engine.step == "missing" and engine.problem == "" and (tmp_path / "own" / e.FILE).with_suffix(".part").stat().st_size >= 500_000


def test_the_pages_are_told_how_far_qwen_is_and_jobs_can_be_kept_and_deleted(tmp_path, files):
    engine, keep = _engine(tmp_path), tmp_path / "jobs.json"
    with web.Server(0, engine=engine, keep=keep) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def call(path, **body):
            ask = urllib.request.Request(f"http://127.0.0.1:{server.server_port}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(ask, timeout=20).read())

        assert call("/api/qwen")["step"] == "missing"
        call("/api/qwen", do="load")
        end = time.monotonic() + 20
        while engine.step != "resting" and time.monotonic() < end:
            time.sleep(0.05)
        assert call("/api/qwen")["step"] == "resting"
        assert call("/api/jobs") == {"jobs": []}
        server.shutdown()


def test_earlier_jobs_open_again_and_can_be_deleted(tmp_path):
    keep = tmp_path / "jobs.json"
    with web.Server(0, keep=keep) as server:
        server.write({"a": {"when": 1, "state": {"request": "one", "phase": "done"}}, "b": {"when": 2, "state": {"request": "two", "phase": "done", "skill": {"id": "s"}}}})
        assert [j["request"] for j in server.jobs({})["jobs"]] == ["two", "one"]
        assert server.jobs({"open": "a"})["state"]["request"] == "one"
        assert [j["id"] for j in server.jobs({"forget": "b"})["jobs"]] == ["a"]
        assert server.jobs({"forget": "all"}) == {"jobs": []} and "one" not in keep.read_text(encoding="utf-8")


def test_a_hung_start_is_tried_again_and_then_without_the_graphics_card(tmp_path, monkeypatch):
    listed = "  Vulkan1: NVIDIA GeForce RTX 4050 Laptop GPU (6141 MiB, 5500 MiB free)\n"
    for works, device in ((1, "NVIDIA GeForce RTX 4050 Laptop GPU"), (2, "the processor"), (9, "")):
        engine, tried = _engine(tmp_path), []
        engine.program.write_bytes(b"")

        def launch(model, on, wait, engine=engine, tried=tried, works=works):
            engine.on = on
            tried.append((on, wait))
            return len(tried) > works

        monkeypatch.setattr(engine, "model", lambda: tmp_path / "m")
        monkeypatch.setattr(engine, "_run", lambda *_: listed)
        monkeypatch.setattr(engine, "_launch", launch)
        monkeypatch.setattr(engine, "_warm", lambda: None)
        monkeypatch.setattr(engine, "_watch", lambda _: None)
        engine._try_start()
        assert tried == [("Vulkan1", e.HUNG), ("Vulkan1", e.START), ("none", e.START)][: works + 1]
        assert (engine.step, engine.device) == (("ready", device) if device else ("failed", ""))
