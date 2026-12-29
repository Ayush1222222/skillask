"""A fake model server, and answers in the form of each protocol."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Fake:
    """Answers GET from `lists` and POST from `replies`, which hold (status, object or bytes) or a function."""

    def __init__(self):
        self.seen, self.replies, self.lists = [], [], {}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self, reply):
                if callable(reply):
                    return reply(self)
                status, value = reply
                data = value if isinstance(value, bytes) else json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.seen.append(("GET", self.path, dict(self.headers), None))
                self.answer(fake.lists.get(self.path, (404, {})))

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.seen.append(("POST", self.path, dict(self.headers), body))
                self.answer(fake.replies.pop(0))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.handle_error = lambda *_: None
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    @property
    def posts(self):
        return [body for method, _, _, body in self.seen if method == "POST"]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def good(*questions, skill="none"):
    return json.dumps({"questions": [{"question": q, "topic": "use", "options": ["A", "B"], "several": False} for q in questions],
                       "brief": {"goal": "g", "must": [], "assumptions": ["x"], "skill": skill, "skill_reason": "r"}})


def ollama(text, **more):
    return 200, {"message": {"role": "assistant", "content": text}, "done_reason": "stop", **more}


def chat(text, finish="stop"):
    return 200, {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


def claude(text, stop="end_turn"):
    return 200, {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}], "stop_reason": stop}


def trickle(handler):
    """Sends a byte now and then, forever: a timeout for each read would never end this."""
    handler.send_response(200)
    handler.send_header("Content-Length", "100000")
    handler.end_headers()
    for _ in range(200):
        handler.wfile.write(b" ")
        handler.wfile.flush()
        time.sleep(0.05)


def hang_up(handler):
    handler.close_connection = True
    handler.connection.close()
