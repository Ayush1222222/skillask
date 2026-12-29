# SkillGate shared contract

Frozen interfaces between the four workstreams. Python >= 3.11, Windows and Linux. Core dependency: PyYAML only. Always open text files with `encoding="utf-8"`.

## Ownership
| Path | Owner |
|---|---|
| `registry/`, `tests/test_registry.py` | skill-curator |
| `src/router/`, `tests/router/` | router-architect |
| `src/skillgate/`, `.claude/hooks/`, `tests/hooks/` | hook-integrator |
| `benchmarks/`, `tests/bench/` | bench-prover |
| `pyproject.toml`, `docs/`, `README.md`, `.env.example` | lead |

## Skill file: `registry/skills/<id>.md`
31 files: 23 real skills and 8 distractors. The registered evaluation uses its own copy of the first 30 in `benchmarks/frozen_registry/`. YAML frontmatter, then a Markdown body of 1,500 to 6,000 characters.

```yaml
id: frontend-deslop            # equals the file stem, kebab-case
name: Frontend De-slop
description: One or two sentences on what it does and when to use it (used by the vanilla baseline).
kind: skill                    # skill | distractor
triggers_positive: [ ... ]     # 6-12 natural task phrases
triggers_negative: [ ... ]     # 2-6 strings, each "Do NOT route here if ..."
file_signals: ["package.json", "*.tsx"]   # filenames or globs; [] = language-neutral
verification_rules:
  - id: no-default-ai-font     # unique within the skill
    type: regex                # regex | regex_max | regex_required | python_ast
    pattern: '...'             # Python re syntax (all regex types)
    flags: i                   # optional, subset of "ims"
    max: 3                     # regex_max only: violation when matches > max
    check: bare_except         # python_ast only
    files: ["*.css", "*.html"] # basename globs the rule applies to
    message: What is wrong and what to do instead.
    severity: error            # error blocks Stop; warning is feedback only
    bad_example: '...'         # must violate
    good_example: '...'        # must pass
```
- `regex`: each match is a violation at its line. `regex_max`: one violation at the first excess match. `regex_required`: one violation at line 1 if there is no match.
- `python_ast` checks: `bare_except`, `mutable_default_arg`, `eval_or_exec`, `subprocess_shell_true`, `sql_string_building`, `http_call_without_timeout`, `print_call`, `assert_in_production`, `async_blocking_sleep`.
- Patterns must be linear-time in practice: no nested quantifiers.
- Distractors have broad, plausible descriptions and triggers, and may have an empty rule list.

## Router: package `router` (`src/router/`)
```python
from router import route, load_skill, load_registry, RouteResult, Skill
route(prompt: str, cwd: str | Path, *, session_id: str | None = None, prompt_id: str | None = None,
      registry_dir: Path | None = None, config: "RouterConfig | None" = None) -> RouteResult
load_skill(skill_id, registry_dir=None) -> Skill      # fields as in frontmatter, plus .body (sanitized) and .path
load_registry(registry_dir=None) -> list[Skill]
# RouteResult: selected_skills: list[str]; confidence: float; reason: str;
#   candidates: list[{"id": str, "score": float}] (max 5); latency_ms: float;
#   decided_by: "deterministic" | "rerank" | "rerank_fallback" | "empty_prompt";
#   injected_tokens: int; tokens_saved: int; workspace_signals: dict
router.lint.lint_registry(registry_dir) -> list[LintFinding]   # .level error|warning, .code, .skills, .message
```
`route()` never raises for bad input, never exceeds 5 s, and appends one JSON line to `<log dir>/routes.jsonl` with: `ts, session_id, prompt_id, prompt_sha256, cwd, latency_ms, stage_ms, candidates, winner, selected_skills, confidence, reason, decided_by, injected_tokens, tokens_saved`. The raw prompt is not logged unless `SKILLGATE_LOG_PROMPTS=1`.
`tokens_saved` = tokens of all skill bodies minus injected tokens, i.e. against a hypothetical full dump. Token estimate: `ceil(len(text) / 4)`.

## Environment (also read from `<SKILLGATE_HOME>/.env`; real env wins)
| Name | Default |
|---|---|
| `SKILLGATE_HOME` | repo root, found from the package location |
| `SKILLGATE_REGISTRY` | `<home>/registry/skills` |
| `SKILLGATE_LOG_DIR` | `<home>/logs` |
| `SKILLGATE_STATE_DIR` | `<home>/.skillgate/state` |
| `SKILLGATE_CACHE_DIR` | `<home>/.skillgate/cache` |
| `SKILLGATE_EMBEDDINGS` | `off` (`off`, `local`, `sentence-transformers`, `openai`, `gemini`) |
| `SKILLGATE_RERANKER` | `off` (`off`, `anthropic`, `gemini`, `ollama`) |
| `SKILLGATE_RERANK_MODEL` | provider default |
| `SKILLGATE_RERANK_TIMEOUT` | `3` seconds, hard maximum 3 |
| `SKILLGATE_THRESHOLD` | router default |
| `SKILLGATE_DISABLED` | unset; `1` makes every hook a no-op |

`SKILLGATE_EMBEDDINGS=local` runs two small models on this PC and sends nothing out. It needs `pip install -e ".[local-ir]"`, one `python -m router.engine --build`, and a running `skillgate daemon`, which keeps the models loaded.

Text that Claude Code adds by itself (task notices, reminders, command output, "interrupted" marks, compaction summaries) is removed before routing. If nothing else is left, no skill is selected and `decided_by` is `prefilter`.

A request to build a new site, page or app is recognised by its wording before any topic matching (`router.intent.is_build_request`), selects `bold-full-build` and has `decided_by` = `task_kind`. Topic matching may select that skill only when the text asks for something to be made.

Networked stages are opt-in because they send the user's prompt to a third party.

## Hooks
Live-verified stdin fields: `session_id, prompt_id, cwd, hook_event_name`, plus `prompt` (UserPromptSubmit); `tool_name, tool_input.file_path` (PostToolUse); `stop_hook_active` (Stop). `prompt_id` stays the same across Stop retries.

State file `<state dir>/<session_id sanitized>.json`:
`{"session_id", "prompt_id", "cwd", "active_skill": str|null, "files": [abs paths], "stop_blocks": int, "updated_at"}`. Each UserPromptSubmit replaces it.

Injected context: at most 9,500 characters: a compliance directive naming the skill, then the sanitized body.
PostToolUse tracks the edited file and reports violations. Stop re-reads tracked files from disk; on `error` violations it writes `path:line rule-id message` lines to stderr and exits 2, at most 2 times per `prompt_id`, then exits 0.
Known gap: files written through Bash are not tracked.

`skillgate.verifier.check_file(path, rules, content=None) -> list[Violation]` (`.file .line .rule_id .message .severity .excerpt`), and `check_files(paths, rules)`. The benchmark scores with the same verifier.

## CLI (`skillgate`)
`install [--project DIR]`, `uninstall [--project DIR]`, `status [--project DIR]`, `lint [--strict] [--json]`, `route "<prompt>" [--cwd DIR] [--json]`. Default project: current directory.
Hook commands use Claude Code's shell-free `args` form: the absolute venv interpreter, `-I -c <bootstrap>`, then the absolute script path in `<home>/.claude/hooks/`. The bootstrap makes a missing script exit 0; plain `python missing.py` exits 2, which would block every prompt.

`<log dir>/gate.jsonl` records blocked and unresolved Stops; `<log dir>/hook_errors.log` records hook failures.

## Additions for the final evaluation
- **Diff scope:** PostToolUse and Stop report only violations beyond the file's content when it was first touched in the prompt (`tool_response.originalFile`; `type: "create"` means new). An unknown original never blocks and is logged to `hook_errors.log`. The state file gains `baselines` (path to rule/line hashes and counts).
- **Verifier:** `new_violations(path, rules, before, after)` (`before=None` means a new file), built on `make_baseline`, `unknown_baseline` and `violations_beyond`.
- **CLI:** `install --router-only` (prompt hook only, no enforcement sentence in the injected text); `daemon [--port 0] [--idle-minutes 30] [--stop]` (called `serve` before; `serve` with `--idle-minutes` or `--stop` still means the daemon); `status` shows mode and daemon. A flag may follow the script path in the hook command.
- **Daemon:** optional, loopback only, with a token in `<home>/.skillgate/daemon/`. The prompt hook uses it when its settings match, otherwise it routes in-process. It is never started automatically.

## Asking step
`skillgate.brain.think(state, provider=None, stopped=None)` runs one round and returns `step`:
- `ask`: up to 4 `questions` (`question, topic, options` (2 to 4), `several`), at most 2 rounds.
- `go`: nothing left to ask. `brief` holds `goal, must, assumptions, skill, skill_reason`. A skill id that isn't in the catalogue becomes `none`.
- `not_asked`: the model could not be used. `reason` says why, there are no questions and no brief.

`brain.for_claude(request, answers)` builds the message from the person's own words only. The brief is shown to the person and never passed on.
`skillgate.providers.choose(kind, model)` picks the model, `ask()` calls it. Settings are in `.env.example`. The web API is in [ARCHITECTURE.md](ARCHITECTURE.md).
CLI: `think`, `models`, `doctor`, `serve [--port 8765]`. `think` exits with 3 for `not_asked`.
