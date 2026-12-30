"""Command line: install, uninstall, status, lint, route, think, find, used, mcp, models, doctor, serve, daemon.

Exit codes: 0 ok, 1 problem found (status: broken or not installed), 2 wrong usage, 3 the model could not be asked and
`think` returned the request unchanged.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from typing import Any

from . import daemon, installer, paths, providers
from .providers import BrainError


def _plain(value: Any) -> Any:
    return dataclasses.asdict(value) if dataclasses.is_dataclass(value) else vars(value)


def _print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False, default=str))


def _install(args: argparse.Namespace) -> int:
    print(installer.install(args.project, router_only=args.router_only))
    return 0


def _uninstall(args: argparse.Namespace) -> int:
    print(installer.uninstall(args.project))
    return 0


def _status(args: argparse.Namespace) -> int:
    healthy, lines = installer.status(args.project)
    print("\n".join(lines))
    return 0 if healthy else 1


def _lint(args: argparse.Namespace) -> int:
    from router.lint import lint_registry

    registry = paths.registry_dir()
    if not registry.is_dir():
        raise installer.InstallError(f"registry not found: {registry}")
    findings = lint_registry(registry)
    errors = sum(f.level == "error" for f in findings)
    if args.json:
        _print_json([_plain(f) for f in findings])
    else:
        for f in findings:
            print(f"{f.level.upper():7} {f.code} [{', '.join(f.skills)}] {f.message}")
        print(f"{errors} errors, {len(findings) - errors} warnings in {registry}")
    return 1 if errors or (args.strict and findings) else 0


def _route(args: argparse.Namespace) -> int:
    from router import route

    result = route(args.prompt, args.cwd)
    if args.json:
        _print_json(_plain(result))
        return 0
    print(f"Skill:      {', '.join(result.selected_skills) or 'none'}")
    print(f"Confidence: {result.confidence:.2f} ({result.decided_by}, {result.latency_ms:.0f} ms)")
    print(f"Reason:     {result.reason}")
    for candidate in result.candidates:
        print(f"  {candidate['score']:.3f}  {candidate['id']}")
    return 0


def _daemon(args: argparse.Namespace) -> int:
    if args.stop:
        print(daemon.stop())
        return 0
    print(f"SkillAsk daemon stopped: {daemon.serve(args.port, args.idle_minutes or 30.0)}")
    return 0


def _serve(args: argparse.Namespace) -> int:
    if args.stop or args.idle_minutes:  # `serve` was the daemon's name before, and the frozen benchmark still uses it
        args.port = args.port or 0
        return _daemon(args)
    from . import web

    return web.serve(web.PORT if args.port is None else args.port, args.provider, args.model)


def _think(args: argparse.Namespace) -> int:
    from . import brain_cli

    if args.state:
        got = brain_cli.one_round(args.state, args.provider, args.model)
        _print_json(got)
    else:
        got = brain_cli.talk(args.request, args.cwd, kind=args.provider, model=args.model)
    return 3 if got["step"] == "not_asked" else 0


def _mcp(args: argparse.Namespace) -> int:
    try:
        from . import mcp_server
    except ModuleNotFoundError as error:
        if (error.name or "").split(".")[0] not in ("mcp", "mcp_types", "pydantic"):
            raise
        raise ImportError('the MCP server needs one more package: pip install "mcp>=2.4,<3"') from None  # never "skillask[mcp]": SkillAsk is not on PyPI
    return mcp_server.main()


def _find(args: argparse.Namespace) -> int:
    from . import github_skills

    words = github_skills.clean_words(args.words)
    repo = github_skills.repo_name(args.repo) if args.repo else ""
    if args.repo and not repo:
        raise ValueError("--repo must be owner/name or a GitHub link")
    print(f"Asking GitHub for: {' '.join(words)}" + (f" in {repo}" if repo else ""), file=sys.stderr)
    try:
        found = github_skills.find(words, repo)
    except github_skills.SearchError as error:
        print(f"skillask: {error}", file=sys.stderr)
        return 1
    if args.json:
        _print_json([{k: v for k, v in s.items() if k != "text"} for s in found])
        return 0
    for s in found:
        print(f"\n{s['name']}  ({s['repo']}, {s['stars']} stars, {s['licence']})\n  {s['about'][:300]}\n  {s['url']}")
    print("\nStrangers wrote these. Read one before you use it.")
    return 0


def _used(args: argparse.Namespace) -> int:
    from . import used

    if args.clear:
        print("Deleted." if used.clear() else "There was nothing to delete.")
    elif args.page:
        import webbrowser

        page = used.write_page()
        print(page)
        webbrowser.open(page.as_uri())
    elif args.json:
        _print_json(used.jobs())
    else:
        print(used.as_text(used.jobs(max(1, args.last))))
    return 0


def _models(args: argparse.Namespace) -> int:
    found = providers.find()
    for server in found:
        print(f"{server.label}: {', '.join(server.models) or 'running, but it has no model that can chat'}")
    if not found:
        print("No model server answers on this computer.")
    try:
        chosen = providers.choose(args.provider, args.model)
    except BrainError as error:
        print(f"\nThe asking step can't run yet: {error}")
        return 1
    print(f"\nThe asking step uses {chosen.model} ({chosen.label}). "
          + ("It runs on this computer." if chosen.local else "Your request leaves this computer, and it may cost money."))
    return 0


def _doctor(args: argparse.Namespace) -> int:
    from .doctor import check_up

    results = check_up(args.provider, args.model)
    for good, name, text in results:
        print(f"{'ok ' if good else 'FIX'}  {name}: {text}")
    return 0 if all(good for good, _, _ in results) else 1


def _minutes(text: str) -> float:
    value = float(text)
    if not 0 < value <= 60 * 24 * 7:
        raise ValueError(text)
    return value


def _port(text: str) -> int:
    value = int(text)
    if not 0 <= value <= 65535:
        raise ValueError(text)
    return value


def _model_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--provider", default="", choices=providers.KINDS, help="default: SKILLASK_PROVIDER, or a local model")
    command.add_argument("--model", default="", metavar="NAME", help="default: SKILLASK_MODEL, or the first one found")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skillask", description="Asks what a request forgot, and finds a skill that fits")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, action, text in (
        ("install", _install, "add the hooks to a project's .claude/settings.json"),
        ("uninstall", _uninstall, "remove SkillAsk's hooks from a project"),
        ("status", _status, "check that the hooks are installed and can run"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--project", default=".", metavar="DIR", help="default: current directory")
        command.set_defaults(action=action)
        if name == "install":
            command.add_argument(paths.ROUTER_ONLY, action="store_true",
                                 help="inject skills but do not check or block anything")
    lint = commands.add_parser("lint", help="find overlapping and black-hole skills")
    lint.add_argument("--strict", action="store_true", help="fail on warnings too")
    lint.add_argument("--json", action="store_true")
    lint.set_defaults(action=_lint)
    route = commands.add_parser("route", help="show which skill a prompt would activate")
    route.add_argument("prompt")
    route.add_argument("--cwd", default=".", metavar="DIR")
    route.add_argument("--json", action="store_true")
    route.set_defaults(action=_route)
    think = commands.add_parser("think", help="ask what you really want, then give you a better message and a skill")
    what = think.add_mutually_exclusive_group(required=True)
    what.add_argument("request", nargs="?")
    what.add_argument("--state", metavar="FILE", help="one round for a program: JSON in, JSON out (- for stdin)")
    think.add_argument("--cwd", default=".", metavar="DIR")
    think.set_defaults(action=_think)
    _model_options(think)
    find = commands.add_parser("find", help="search GitHub for a skill; sends only the words you type")
    find.add_argument("words", nargs="+")
    find.add_argument("--repo", default="", metavar="OWNER/NAME", help="look in this repo only")
    find.add_argument("--json", action="store_true")
    find.set_defaults(action=_find)
    was = commands.add_parser("used", help="show which skill was found and given to your agent")
    how = was.add_mutually_exclusive_group()
    how.add_argument("--page", action="store_true", help="open it as a page in your browser")
    how.add_argument("--json", action="store_true")
    how.add_argument("--clear", action="store_true", help="delete the record from this computer")
    was.add_argument("--last", type=int, default=5, metavar="N", help="how many jobs to show (default: 5)")
    was.set_defaults(action=_used)
    commands.add_parser("mcp", help="run as an MCP server, for Claude Code and other agents").set_defaults(action=_mcp)
    for name, action, text in (("models", _models, "list the models found on this computer and the one that would be used"),
                               ("doctor", _doctor, "check the setup and say what to fix")):
        command = commands.add_parser(name, help=text)
        _model_options(command)
        command.set_defaults(action=action)
    serve = commands.add_parser("serve", help="show the app's pages in your browser, with a model you have")
    _model_options(serve)
    serve.add_argument("--port", type=_port, help="default: 8765")
    serve.add_argument("--idle-minutes", type=_minutes, help=argparse.SUPPRESS)
    serve.add_argument("--stop", action="store_true", help=argparse.SUPPRESS)
    serve.set_defaults(action=_serve)
    keep = commands.add_parser("daemon", help="keep the router loaded so that prompts route faster (optional)")
    keep.add_argument("--port", type=_port, default=0, help="default: any free port")
    keep.add_argument("--idle-minutes", type=_minutes, default=30.0, metavar="N", help="exit after N idle minutes")
    keep.add_argument("--stop", action="store_true", help="stop the running daemon")
    keep.set_defaults(action=_daemon)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    try:
        return args.action(args)
    except (installer.InstallError, daemon.DaemonError, BrainError, OSError, ImportError, ValueError) as exc:
        print(f"skillask: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
