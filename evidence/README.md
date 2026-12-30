# Evidence

**The old name.** SkillAsk was called SkillGate until 30 December 2026. We changed it because other projects already used that name. The test records, their hashes and the prompts keep the old name, because that is what was tested. To run them again, use the last version before the change: [`skillgate-last`](https://github.com/Ayush1222222/skillask/tree/skillgate-last).

The saved runs behind the paper and `docs/FINDINGS.md`: plans written before the runs, tasks, graders, answers and grades.

| Folder | What it holds |
|---|---|
| `reliable/`, `reliable2/` | Everyday programs tested with hidden checks, with and without the missing fact (batch 1 and 2) |
| `brain/` | Tests of the asking step with simulated people |
| `pages2/` | Web pages built five ways, their checks and the last design vote |
| `frontend_pick/`, `triple/` | The first two design votes |
| `general/`, `hard/` | Everyday and analysis tasks |
| `naming/`, `three/`, `grade/` | Naming against loading a skill, router changes, and the regrade of 11 projects |
| `custom_questions/` | One new job, built with no questions, the fixed ones, and the agent's own too. The first test of the MCP server's questions |
| `../benchmarks/` | The frozen main evaluation and the router tests |
| `../site/build/evidence/` | The recording that the website replays |

- Local folder names were replaced with `<local>`. Because of that, some files no longer match the `.sha256` lists, which were made from the originals.
- `benchmarks/freeze.json` holds the hashes of the version that was tested. `src/` is a later version, and the original commits are not included.
- `picks*`, first attempts, run logs and the runs set aside for touching other folders are not published.
- Skills from other people's GitHub repositories are not included. Only their names and results are.
- Raw session logs and rendered pages with screenshots are left out for size. The page source is in the JSON files.
- **Careful:** the `files` fields hold programs written by a language model. The graders run them. Use a throwaway folder or container.
- Some scripts expect the original folder layout and a signed-in Claude Code. They are here to be read; not all of them run as they are.
