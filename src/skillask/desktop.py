"""The app: a window around web.py, with Qwen inside (engine.py). Build it with app/build.py."""

from __future__ import annotations

import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from . import to_claude, web
from .engine import Engine, beside, folder
from .own_key import Brains


class Bridge:
    """What the page may ask of the window."""

    def save(self, name: str, text: str) -> bool:
        """Saves a skill where the person says. The dialog belongs to Windows, so the page can't choose the place."""
        import webview

        got = webview.windows[0].create_file_dialog(webview.FileDialog.SAVE, save_filename=Path(str(name)).name or "SKILL.md")
        where = got[0] if isinstance(got, (list, tuple)) and got else got
        if not where:
            return False
        Path(where).write_text(str(text), encoding="utf-8", newline="\n")
        return True

    def claude(self, text: str) -> dict[str, object]:
        """Opens Claude with the message filled in."""
        return to_claude.send(str(text))


def _show_open() -> bool:
    """Brings the window that is open already to the front."""
    import ctypes

    user = ctypes.WinDLL("user32")
    user.FindWindowExW.restype, user.FindWindowExW.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
    window, kind = ctypes.c_void_p(None), ctypes.create_unicode_buffer(64)
    while True:  # a folder named SkillAsk has the same title, so the kind of window counts too
        window = ctypes.c_void_p(user.FindWindowExW(None, window, None, "SkillAsk"))
        if not window:
            return False
        user.GetClassNameW(window, kind, 64)
        if kind.value.startswith("WindowsForms") and user.IsWindowVisible(window):
            break
    if user.IsIconic(window):
        user.ShowWindow(window, 9)  # 9: back from the taskbar
    user.SetForegroundWindow(window)
    return True


def _alone(wait: float = 20) -> Any:
    """A mark that Windows removes when the app ends. None when the app is open already.

    An app that was just closed needs a moment to end. Opening it again waits for that, instead of doing nothing."""
    if sys.platform != "win32":
        return True
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype, kernel.CloseHandle.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    end = time.monotonic() + wait
    while True:
        mark = kernel.CreateMutexW(None, False, "SkillAsk-app")
        if ctypes.get_last_error() != 183:
            return mark
        kernel.CloseHandle(mark)
        if _show_open() or time.monotonic() > end:
            return None
        time.sleep(0.3)


def icon() -> str | None:
    """The logo for the window and the taskbar: inside the built app, or next to its build script."""
    return next((str(p) for p in (Path(__file__).with_name("icon.ico"), beside() / "icon.ico") if p.is_file()), None)


def dress(window: Any) -> None:
    """Colours the title bar like the side of the app. Windows 10 can't, and keeps its own."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        handle, dwm = ctypes.c_void_p(window.native.Handle.ToInt64()), ctypes.WinDLL("dwmapi")
        for what, colour in ((35, 0x010B1F), (36, 0xFFFFFF)):  # bar and text, as blue, green, red
            dwm.DwmSetWindowAttribute(handle, what, ctypes.byref(ctypes.c_uint32(colour)), 4)
    except (AttributeError, OSError):
        pass


def check() -> int:
    """`SkillAsk.exe --check`: are all parts in the package? Opens no window and starts no model."""
    import json

    engine = Engine()
    with web.Server(0, engine=engine) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        at = f"http://127.0.0.1:{server.server_port}"
        get = lambda path, body=None: urllib.request.urlopen(urllib.request.Request(at + path, body, {"Content-Type": "application/json"}), timeout=60).read()  # noqa: E731
        found = json.loads(get("/api/run", b'{"name":"look","given":["e commerce website"]}'))["got"]
        text = json.loads(get("/api/run", b'{"name":"message","given":["x",[],"online-shop"]}'))["got"]
        good = {"pages": all(p in server.files for p in ("/", "/app.js", "/style.css", "/logo.svg")) and b"SkillAsk" in get("/"), "logo": bool(icon()), "library": found[0]["id"] == "online-shop",
                "own skills": len(text) > 500, "engine": "server" in engine._run("--help") or "usage" in engine._run("--help").lower()}
        server.shutdown()
    report = "\n".join(f"{name}: {'ok' if ok else 'MISSING'}" for name, ok in good.items())
    if "--to" in sys.argv:
        Path(sys.argv[sys.argv.index("--to") + 1]).write_text(report + "\n", encoding="utf-8")
    if sys.stdout:
        print(report)
    return 0 if all(good.values()) else 1


def main() -> int:
    if "--check" in sys.argv:
        try:
            return check()
        except Exception:
            if "--to" in sys.argv:
                import traceback

                Path(sys.argv[sys.argv.index("--to") + 1]).write_text("MISSING\n" + traceback.format_exc(), encoding="utf-8")
            raise
    mark = _alone()
    if not mark:
        return 0
    import webview

    if sys.platform == "win32" and not getattr(sys, "frozen", False):
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SkillAsk")  # else the taskbar shows Python
    engine, brains = Engine(), Brains(folder() / "brain.json")
    engine.wanted = brains.provider() is None
    try:
        with web.Server(0, engine=engine, keep=folder() / "jobs.json", brains=brains) as server:
            threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
            window = webview.create_window("SkillAsk", f"http://127.0.0.1:{server.server_port}/", js_api=Bridge(), width=1280, height=860, min_size=(760, 600), background_color="#ff5200", text_select=True)
            window.events.before_show += lambda: dress(window)
            if engine.model():
                engine.wake()
            webview.start(private_mode=True, icon=icon())
            engine.close()  # first, so that a question that is still running ends
            server.shutdown()
    finally:
        engine.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
