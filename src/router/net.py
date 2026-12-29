"""One JSON POST with a real wall-clock deadline, using only the standard library."""
from __future__ import annotations

import json
import threading
from typing import Any

MAX_RESPONSE = 8_000_000


class NetError(Exception):
    """Carries a short, safe label. Never the response body, URL or headers."""


def _post(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> Any:
    import urllib.error
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):  # a redirect would forward the API key
            return None

    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"content-type": "application/json", "user-agent": "skillgate-router", **headers},
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
            data = response.read(MAX_RESPONSE + 1)
    except urllib.error.HTTPError as error:
        error.close()
        raise NetError(f"http {error.code}") from None
    except TimeoutError:
        raise NetError("timeout") from None
    except (urllib.error.URLError, OSError, ValueError) as error:
        timed_out = isinstance(getattr(error, "reason", None), TimeoutError)
        raise NetError("timeout" if timed_out else "network error") from None
    if len(data) > MAX_RESPONSE:
        raise NetError("response too large")
    try:
        return json.loads(data)
    except (ValueError, RecursionError):
        raise NetError("invalid json") from None


def run_with_deadline(function, seconds: float) -> Any:
    """Run `function` and give up after `seconds`, whatever it is doing.

    urllib's timeout restarts on every socket read, so a server that trickles bytes can outlast it.
    The thread is a daemon: an abandoned request cannot keep the hook process alive.
    """
    if seconds <= 0:
        raise NetError("no time left")
    box: dict[str, Any] = {}

    def work() -> None:
        try:
            box["value"] = function()
        except NetError as error:
            box["error"] = error
        except BaseException as error:  # noqa: BLE001 - reported by type only
            box["error"] = NetError(type(error).__name__)

    thread = threading.Thread(target=work, daemon=True, name="skillgate-net")
    thread.start()
    thread.join(seconds)
    if "value" in box:
        return box["value"]
    raise box.get("error") or NetError("timeout")


def post_json(url: str, body: dict[str, Any], headers: dict[str, str], seconds: float) -> Any:
    return run_with_deadline(lambda: _post(url, body, headers, max(seconds, 0.05)), seconds)
