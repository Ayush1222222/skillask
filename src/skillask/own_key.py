"""Which brain the app uses: Qwen inside it, or a service with the person's own key.

A key is typed into the app once. It is checked, encrypted by Windows for this person (DPAPI) and written to one small
file. It leaves this computer only in the header of a request to its own service. No page, log or error ever gets it back.
Where Windows can't encrypt it, it stays in memory until the app closes.

OpenRouter can also give a key after a sign-in in the browser (OAuth with PKCE), so that nobody has to paste one:
openrouter.ai/docs/guides/overview/auth/oauth. The password is typed on OpenRouter's page and never reaches the app.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from . import providers

QWEN = "qwen"
# Name, and the page where a person makes a key.
SERVICES = {"openai": ("OpenAI", "https://platform.openai.com/api-keys"), "anthropic": ("Anthropic", "https://platform.claude.com/settings/keys"),
            "gemini": ("Google Gemini", "https://aistudio.google.com/apikey"), "openrouter": ("OpenRouter", "https://openrouter.ai/settings/keys"),
            "groq": ("Groq", "https://console.groq.com/keys"), "mistral": ("Mistral", "https://console.mistral.ai/api-keys"),
            "deepseek": ("DeepSeek", "https://platform.deepseek.com/api_keys")}

SIGN_IN = "https://openrouter.ai/auth"
WAIT = 600  # seconds; OpenRouter's code is good for ten minutes
LIMIT = 5  # dollars, filled in on OpenRouter's page. The person can change it there


def _windows(data: bytes, lock: bool) -> bytes:
    """Lets Windows encrypt or open something for the person who is signed in. Nobody else on this computer can open it."""
    import ctypes
    from ctypes import wintypes as w

    class Blob(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    held = ctypes.create_string_buffer(data, len(data))
    given, made = Blob(len(data), ctypes.cast(held, ctypes.POINTER(ctypes.c_char))), Blob()
    work = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    if not work(ctypes.byref(given), None, None, None, None, 1, ctypes.byref(made)):  # 1: never show a window
        raise OSError("Windows could not encrypt or open it")
    try:
        return ctypes.string_at(made.data, made.size)
    finally:
        kernel.LocalFree(made.data)


def clean(key: Any) -> str:
    """The key without what comes along when copying. Raises ValueError, never with the key in it."""
    key = key.strip().strip("\"'") if isinstance(key, str) else ""
    if not 8 <= len(key) <= 500 or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("That doesn't look like a key. Copy it again, without spaces")
    return key


class Brains:
    def __init__(self, file: Path | None = None):
        self.file, self.lock = file, threading.Lock()
        self.use, self.keys, self.models = QWEN, {}, {}
        self.waiting: tuple[str, str, float] | None = None  # the sign-in that is open: state, verifier, end
        self.problem = ""  # why the last sign-in failed
        try:
            kept = json.loads(file.read_text(encoding="utf-8")) if file else {}
            for kind, value in kept.get("keys", {}).items():
                if kind in SERVICES and sys.platform == "win32":
                    self.keys[kind] = clean(_windows(base64.b64decode(value), False).decode("ascii"))
            self.models = {k: v for k, v in kept.get("models", {}).items() if k in SERVICES and isinstance(v, str)}
            if kept.get("use") in self.keys and self.models.get(kept["use"]):
                self.use = kept["use"]
        except (OSError, ValueError, AttributeError, TypeError):
            pass  # no file yet, or one from another person or computer: the key has to be given again

    def __repr__(self) -> str:
        return f"Brains({self.use})"

    def provider(self) -> providers.Provider | None:
        """The service to ask, or None for Qwen."""
        with self.lock:
            return None if self.use == QWEN else providers.service(self.use, self.keys[self.use], self.models[self.use])

    def state(self) -> dict[str, Any]:
        with self.lock:
            signing = bool(self.waiting and time.monotonic() < self.waiting[2])
            return {"use": self.use, "signing": signing, "problem": self.problem, "kept": sys.platform == "win32",
                    "services": [{"id": k, "label": label, "page": page, "key": k in self.keys, "model": self.models.get(k, "")} for k, (label, page) in SERVICES.items()]}

    def sign_in(self, back: str) -> None:
        """Opens OpenRouter in the person's browser. It sends them to `back` with a code that only this app can use."""
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        with self.lock:
            self.waiting, self.problem = (state, verifier, time.monotonic() + WAIT), ""
        if not webbrowser.open(f"{SIGN_IN}?" + urlencode({"callback_url": back, "code_challenge": proof, "code_challenge_method": "S256", "state": state, "key_label": "SkillAsk", "limit": LIMIT})):
            self.stop_signing()
            raise ValueError("The browser didn't open. Paste a key instead")

    def stop_signing(self) -> None:
        with self.lock:
            self.waiting = None

    def signed_in(self, state: str, code: str) -> bool:
        """The person is back from OpenRouter. Swaps the code for a key, once. False when this isn't the sign-in that is open."""
        with self.lock:
            if not self.waiting or not code or time.monotonic() > self.waiting[2] or not hmac.compare_digest(state.encode(), self.waiting[0].encode()):
                return False
            verifier = self.waiting[1]
            self.waiting = (secrets.token_urlsafe(32), "", self.waiting[2])  # still busy, but this code can't come twice
        problem = ""
        try:
            got = providers.fetch(f"{providers.SERVICES['openrouter'][1]}/auth/keys", {}, {"code": code, "code_verifier": verifier, "code_challenge_method": "S256"}, seconds=20)
            key = clean(got.get("key") if isinstance(got, dict) else "")
            with self.lock:
                self.keys["openrouter"] = key
                self._write()
        except (providers.BrainError, ValueError):
            problem = "OpenRouter didn't finish the sign-in. Try again, or paste a key"
        with self.lock:
            self.waiting, self.problem = None, problem
        return not problem

    def list_models(self, kind: str, key: str = "") -> list[str]:
        """What this key can use. A new key is kept only when the service takes it."""
        new = clean(key) if key else ""
        with self.lock:
            use = new or self.keys.get(kind, "")
        if not use:
            raise ValueError("There is no key for this service yet")
        found = providers.service_models(kind, use)
        if new:
            with self.lock:
                self.keys[kind] = new
                self._write()
        return found

    def choose(self, kind: str, model: str = "") -> None:
        with self.lock:
            if kind != QWEN:
                if kind not in self.keys:
                    raise ValueError("There is no key for this service yet")
                self.models[kind] = model
            self.use = kind
            self._write()

    def forget(self, kind: str) -> None:
        with self.lock:
            self.keys.pop(kind, None)
            self.models.pop(kind, None)
            if self.use == kind:
                self.use = QWEN
            self._write()

    def _write(self) -> None:
        if not self.file or sys.platform != "win32":
            return
        kept = {"use": self.use, "models": self.models, "keys": {k: base64.b64encode(_windows(v.encode("ascii"), True)).decode("ascii") for k, v in self.keys.items()}}
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            new = self.file.with_suffix(".new")
            new.write_text(json.dumps(kept), encoding="utf-8")
            new.replace(self.file)
        except OSError as error:
            print(f"skillask: the choice of brain could not be kept ({type(error).__name__})", file=sys.stderr)
