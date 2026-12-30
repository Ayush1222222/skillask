"""Qwen inside the app. Runs llama.cpp's server as a child of this program, so nobody has to install Ollama or Python.

The model is one file of 2.7 GB. It is looked for next to the app and in the app's own folder. Only when a person asks for
it is it downloaded, from one fixed address, and it is used only when its checksum is right.

Care for the computer: one question at a time, a dedicated graphics chip if there is one, never a small built-in one (it
can hang under this load), otherwise half of the processor. After ten quiet minutes the model leaves the memory.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import providers

NAME = "Qwen 3.5 4B"
FILE = "Qwen3.5-4B-Q4_K_M.gguf"
SIZE = 2_740_937_888
SHA256 = "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"
URL = f"https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/{FILE}"
ROOM, REST, START, ANSWER = 8192, 600, 180, 240  # tokens, then seconds
HUNG = 60  # seconds for the first try on a graphics card. It once hung there, and a second try takes seconds
ENOUGH_MEMORY = 3800  # MiB on the graphics chip
_DEDICATED = re.compile(r"nvidia|geforce|\brtx\b|\bgtx\b|quadro|radeon (?:rx|pro)|\barc\b.*\b[ab]\d{2,3}", re.I)


def folder() -> Path:
    """The app's own folder for this person: the model and the earlier jobs."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "SkillAsk"


def beside() -> Path:
    """The folder of the program itself."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2] / "app"


def pick_device(listed: str) -> tuple[str, str]:
    """(id, name) of the dedicated chip with most memory in what `--list-devices` printed, or ("none", "the processor")."""
    found = re.findall(r"^\s*(\w+\d+): (.+?) \((\d+) MiB", listed, re.M)
    good = [(int(size), key, name) for key, name, size in found if _DEDICATED.search(name) and int(size) >= ENOUGH_MEMORY]
    return max(good)[1:] if good else ("none", "the processor")


class Engine:
    def __init__(self, program: Path | None = None, places: list[Path] | None = None):
        self.program = program or beside() / "engine" / ("llama-server.exe" if sys.platform == "win32" else "llama-server")
        self.places = places or [beside() / "models", folder() / "models"]
        self.lock, self.asking = threading.RLock(), threading.Lock()
        self.process: subprocess.Popen[bytes] | None = None
        self.job: Any = None
        self.key, self.port, self.device, self.used = "", 0, "", 0.0
        self.step, self.progress, self.problem = "missing", 0.0, ""
        self.stop_loading = threading.Event()
        self.closed, self.wanted = False, True  # not wanted: a service with a key does the thinking
        if self.model():
            self.step = "resting"

    # -- the model file

    def model(self) -> Path | None:
        return next((p / FILE for p in self.places if (p / FILE).is_file() and (p / FILE).stat().st_size == SIZE), None)

    def state(self) -> dict[str, Any]:
        return {"step": self.step, "progress": round(self.progress, 3), "problem": self.problem, "name": NAME, "device": self.device, "gigabytes": round(SIZE / 1e9, 1)}

    def get_model(self) -> None:
        """Starts the download in the background, once. An interrupted one goes on where it stopped."""
        with self.lock:
            if self.step in ("loading", "checking") or self.model():
                return
            self.step, self.problem = "loading", ""
            self.stop_loading.clear()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        target = self.places[-1] / FILE
        part = target.with_suffix(".part")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            have = part.stat().st_size if part.exists() else 0
            if shutil.disk_usage(target.parent).free < SIZE - have + 500_000_000:
                raise OSError("there isn't enough free space on the disk. Qwen needs 3.3 GB")
            for attempt in range(6):
                try:
                    self._fetch(part)
                    break
                except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
                    if attempt == 5 or self.stop_loading.wait(2 * attempt + 1):
                        raise OSError(f"the download stopped ({type(error).__name__}). Press the button to go on where it stopped") from None
            if self.stop_loading.is_set():
                self.step = "missing"
                return
            self.step = "checking"
            with part.open("rb") as file:
                if hashlib.file_digest(file, "sha256").hexdigest() != SHA256:
                    file.close()
                    part.unlink()
                    raise OSError("the file arrived damaged and was thrown away. Try again")
            part.replace(target)
            self.step = "resting"
            self.wake()
        except OSError as error:
            self.step, self.problem = "missing", str(error)

    def _fetch(self, part: Path) -> None:
        have = part.stat().st_size if part.exists() else 0
        if have > SIZE:
            part.unlink()
            have = 0
        if have == SIZE:
            return
        ask = urllib.request.Request(URL, headers={"Range": f"bytes={have}-", "User-Agent": "skillask"})
        with urllib.request.urlopen(ask, timeout=30) as reply, part.open("ab" if reply.status == 206 else "wb") as file:
            have = file.tell()
            while not self.stop_loading.is_set() and (block := reply.read(1 << 20)):
                file.write(block)
                have += len(block)
                self.progress = min(1.0, have / SIZE)
        if have < SIZE and not self.stop_loading.is_set():
            raise ConnectionError("cut off")

    # -- the running model

    def wake(self) -> None:
        """Starts Qwen in the background, so that it is ready when the first request is written."""
        if not self.wanted:
            return
        threading.Thread(target=self._try_start, daemon=True).start()

    def _try_start(self) -> None:
        try:
            self.start()
        except providers.BrainError:
            pass  # `problem` says why

    def start(self) -> None:
        with self.lock:
            if self.closed or (self.process and self.process.poll() is None and self.step == "ready"):
                return
            model = self.model()
            if not model:
                raise providers.NotReady("Qwen isn't on this computer yet")
            if not self.program.is_file():
                self.step, self.problem = "failed", "the part that runs Qwen is missing. Install SkillAsk again"
                raise providers.NotReady(self.problem)
            self.step, self.problem = "starting", ""
            device, name = pick_device(self._run("--list-devices"))
            tries = [("none", START)] if device == "none" else [(device, HUNG), (device, START), ("none", START)]
            if not any(self._launch(model, on, wait) for on, wait in tries):
                self.step, self.problem = "failed", "Qwen could not start. Close other large programs and try again"
                raise providers.NotReady(self.problem)
            self.device = name if self.on == device else "the processor"
            self._warm()
            self.step, self.used = "ready", time.monotonic()
            threading.Thread(target=self._watch, args=(self.process,), daemon=True).start()

    def _warm(self) -> None:
        """One word of an answer. The first one is slow, because the graphics chip prepares itself, so it happens before anybody waits."""
        from . import decide

        try:
            self._ask(decide.understand("a website") | {"max_tokens": 1}, lambda: self.closed)
        except providers.BrainError:
            pass  # the real question will say what is wrong

    def _run(self, *given: str) -> str:
        try:
            return subprocess.run([str(self.program), *given], capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL, creationflags=_quiet()).stdout
        except (OSError, subprocess.SubprocessError):
            return ""

    def _launch(self, model: Path, device: str, wait: float = START) -> bool:
        self.stop()
        if self.closed:
            return False
        self.key, self.on = secrets.token_hex(24), device
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        command = [str(self.program), "--model", str(model), "--host", "127.0.0.1", "--port", str(self.port), "--ctx-size", str(ROOM), "--parallel", "1",
                   "--device", device, "--threads", str(max(2, min(8, (os.cpu_count() or 4) // 2))), "--cors-origins", "localhost", "--offline", "--log-disable"]
        clean = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")} | {"LLAMA_API_KEY": self.key}
        try:
            process = self.process = subprocess.Popen(command, cwd=self.program.parent, env=clean, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=_quiet())
        except OSError:
            return False
        self.job = _die_with_me(process)
        end = time.monotonic() + wait
        while time.monotonic() < end and process.poll() is None and not self.closed:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as reply:
                    if reply.status == 200:
                        return True
            except OSError:
                time.sleep(0.3)
        self.stop()
        return False

    def _watch(self, process: subprocess.Popen[bytes]) -> None:
        """Lets the model go after a quiet while. The next question starts it again."""
        while self.process is process and process.poll() is None:
            time.sleep(5)
            if time.monotonic() - self.used > REST and self.asking.acquire(blocking=False):
                try:
                    with self.lock:
                        if self.process is process and time.monotonic() - self.used > REST:
                            self.stop()
                            self.step = "resting"
                finally:
                    self.asking.release()

    def ask(self, call: dict[str, Any], stopped: Callable[[], bool] | None = None) -> str:
        """The model's answer to one call from mind.py."""
        with self.asking:
            self.start()
            self.used = time.monotonic()
            try:
                return self._ask(call, stopped)
            finally:
                self.used = time.monotonic()
                if self.process and self.process.poll() is not None:
                    self.step = "resting"  # it crashed. The next question starts it again

    def want(self, yes: bool) -> None:
        """Whether Qwen is the one that thinks. If not, it leaves the memory."""
        self.wanted = yes
        if yes and self.model():
            self.wake()
        elif not yes:
            threading.Thread(target=self._rest, daemon=True).start()

    def _rest(self) -> None:
        with self.asking, self.lock:  # after the answer it is working on
            if not self.wanted and self.process:
                self.stop()
                self.step = "resting"

    def _ask(self, call: dict[str, Any], stopped: Callable[[], bool] | None) -> str:
        body = {"messages": call["messages"], "stream": False, "temperature": 0, "max_tokens": call["max_tokens"], "chat_template_kwargs": {"enable_thinking": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": call["schema"]}}}
        try:
            reply = providers.fetch(f"http://127.0.0.1:{self.port}/v1/chat/completions", {"authorization": f"Bearer {self.key}"}, body, seconds=ANSWER, stopped=stopped)
            return str(reply["choices"][0]["message"]["content"] or "")
        except (KeyError, IndexError, TypeError):
            raise providers.BadAnswer("Qwen's reply had an unknown form") from None

    def stop(self) -> None:
        process, self.process = self.process, None
        if process and process.poll() is None:
            process.kill()
            process.wait(10)

    def close(self) -> None:
        self.closed = True
        self.stop_loading.set()
        self.stop()


def _quiet() -> int:
    return subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 0


def _die_with_me(process: subprocess.Popen[bytes]) -> Any:
    """Windows ends the child when this program ends, also when this program crashes. The result has to be kept."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes as w

    class Limits(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("flags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD),
                    ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = w.HANDLE
    kernel.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job, limits = kernel.CreateJobObjectW(None, None), Limits(flags=0x2000)  # kill on close
    if not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) or not kernel.AssignProcessToJobObject(job, int(process._handle)):
        return None
    return job
