"""``skillgate daemon`` lifetime, failures and access."""

import json
import os
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from daemon_fixtures import Server

ROUTE = "route('review the sql query', {cwd!r})"


@pytest.fixture
def server(home):
    value = Server(home)
    yield value
    value.close()


def ask_route(server, **env):
    return server.ask(ROUTE.format(cwd=str(server.home.project)), **env)


@pytest.mark.parametrize("file", ["router/scoring.py", "skillgate/hooks.py"])
def test_code_change_stops_the_daemon(server, file):
    server.start()
    path = server.home.root / "src" / file
    path.write_text(path.read_text("utf-8") + "\n# changed\n", encoding="utf-8")
    os.utime(path, (1, 1))  # an older time counts too
    assert ask_route(server) is None
    assert "source code changed" in server.wait()
    assert not server.file.exists()
    assert server.home.prompt("tune a slow sql query").returncode == 0


def test_another_copy_of_the_code_is_declined(server, tmp_path):
    import shutil

    server.start()
    shutil.copytree(server.home.root / "src", tmp_path / "copy")
    assert server.ask(ROUTE.format(cwd=str(tmp_path)), source=tmp_path / "copy") is None
    assert server.status()["declined"] == 1


def test_one_instance_status_and_stop(server):
    assert "not running" in server.cli("daemon", "--stop").stdout
    server.start()
    second = server.cli("daemon")
    assert second.returncode == 1 and "already running" in second.stderr
    assert server.status()["ok"]  # and the first one still answers
    project = str(server.home.project)
    server.cli("install", "--project", project)
    status = server.cli("status", "--project", project)
    assert status.returncode == 0 and f"Daemon:   running (pid {server.status()['pid']}" in status.stdout
    assert "stopped" in server.cli("daemon", "--stop").stdout
    assert "stopped by request" in server.wait()
    assert not server.file.exists()
    server.start()  # and it can start again


def test_idle_exit_and_removed_file(server):
    server.start("--idle-minutes", "0.03")
    assert "idle" in server.wait() and not server.file.exists()
    server.start()
    server.file.unlink()
    assert "was removed" in server.wait()
    assert server.cli("daemon", "--idle-minutes", "0").returncode == 2


def test_crashed_daemon_costs_no_time_and_can_be_replaced(server):
    server.start()
    server.process.kill()
    server.process.communicate()
    assert server.file.exists()
    timed = "min(__import__('timeit').repeat(lambda: call('status'), number=1, repeat=3))"
    assert server.ask(timed) < 0.15
    assert server.home.prompt("tune a slow sql query").returncode == 0
    server.start()
    assert server.status()["ok"]


def test_wrong_token_and_garbage_get_no_answer(server):
    server.start()
    port = json.loads(server.file.read_text("utf-8"))["port"]
    for message in (b'{"op": "stop"}\n', b'{"token": "x", "op": "stop"}\n', b"garbage\n", b"[]\n", b'{"token": 5}\n', b"\n"):
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall(message)
            assert connection.recv(100) == b""
    assert server.status()["ok"]


def test_silent_daemon_falls_back_within_the_limit(home):
    """A listener that accepts and never answers, with the lock held."""
    from skillgate import daemon_client

    folder = home.root / ".skillgate/daemon"
    folder.mkdir(parents=True)
    lock = os.open(folder / "daemon.lock", os.O_RDWR | os.O_CREAT)
    with socket.create_server(("127.0.0.1", 0)) as listener:
        (folder / "daemon.json").write_text(json.dumps({"port": listener.getsockname()[1], "token": "t"}), encoding="utf-8")
        assert daemon_client.try_lock(lock)
        started = time.monotonic()
        assert b"additionalContext" in home.prompt().stdout
        assert 1.4 < time.monotonic() - started < 6
    os.close(lock)


@pytest.mark.parametrize("content", ["", "{", "[]", '{"port": 1}', '{"port": "x", "token": "t"}', '{"port": 99999999, "token": "t"}'])
def test_broken_discovery_file_is_ignored(home, content):
    from skillgate import daemon_client

    folder = home.root / ".skillgate/daemon"
    folder.mkdir(parents=True)
    (folder / "daemon.json").write_text(content, encoding="utf-8")
    lock = os.open(folder / "daemon.lock", os.O_RDWR | os.O_CREAT)
    assert daemon_client.try_lock(lock)
    assert b"additionalContext" in home.prompt().stdout
    os.close(lock)


def test_parallel_requests(server):
    server.start()
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: ask_route(server), range(24)))
    assert all(reply and reply["ok"] for reply in replies)
    assert len({json.dumps(reply["result"]["candidates"]) for reply in replies}) == 1
    assert server.status()["served"] == 24 == server.routes()


def test_only_the_user_can_read_the_token(server):
    server.start()
    if os.name != "nt":
        assert server.file.stat().st_mode & 0o777 == 0o600 and server.file.parent.stat().st_mode & 0o777 == 0o700
        return
    for path in (server.file, server.file.parent):
        shown = subprocess.run(["icacls", str(path)], capture_output=True, text=True, errors="replace").stdout
        entries = [line for line in shown.replace(str(path), "").splitlines() if ":(" in line]
        assert len(entries) == 1 and os.environ["USERNAME"].lower() in entries[0].lower(), shown


def test_relative_folders_are_refused(server):
    done = server.cli("daemon", SKILLGATE_REGISTRY="registry/skills")
    assert done.returncode == 1 and "absolute" in done.stderr
