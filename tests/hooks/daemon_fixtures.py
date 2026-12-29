"""Start and stop ``skillgate daemon`` for a temporary home with the real router."""

import json
import subprocess
import sys

CLI = "import sys; sys.path.insert(0, sys.argv.pop(1)); from skillgate.cli import main; sys.exit(main())"
CLIENT = (
    "import json,sys; sys.path.insert(0, sys.argv[1]); from skillgate.daemon_client import call, caller_settings, route\n"
    "for line in sys.stdin: print(json.dumps({call}), flush=True)"
)


class Server:
    def __init__(self, home):
        self.home = home.with_real_router()
        self.file = home.root / ".skillgate/daemon/daemon.json"
        self.process = None

    def cli(self, *args, **env):
        return subprocess.run([sys.executable, "-I", "-c", CLI, str(self.home.root / "src"), *args], capture_output=True,
                              text=True, encoding="utf-8", env={**self.home.env, **env}, cwd=self.home.project, timeout=60)

    def start(self, *args, **env):
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-c", CLI, str(self.home.root / "src"), "daemon", *args], stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", env={**self.home.env, **env}, cwd=self.home.project)
        line = self.process.stdout.readline()
        assert "daemon on 127.0.0.1" in line, line + self.process.communicate(timeout=30)[0]
        return self

    def wait(self) -> str:
        return self.process.communicate(timeout=30)[0]

    def status(self) -> dict:
        return self.ask("call('status')")

    def ask(self, call, source=None, **env):
        done = subprocess.run([sys.executable, "-I", "-c", CLIENT.replace("{call}", call), str(source or self.home.root / "src")],
                              input="{}\n", capture_output=True, text=True, encoding="utf-8", env={**self.home.env, **env},
                              cwd=self.home.project, timeout=60)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    def routes(self) -> int:
        """Lines in the route log: one per decision, whoever made it."""
        path = self.home.root / "logs/routes.jsonl"
        return len(path.read_text("utf-8").splitlines()) if path.exists() else 0

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.communicate()
