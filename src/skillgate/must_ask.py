"""The questions SkillGate always asks. Code decides this, not a model, so nobody can forget or skip them.

In our tests the programs failed on daily life that nobody had mentioned: several people at once, a second run,
a stop halfway. A question is left out only when the request already answers it, and that is checked word for word.
"""

from __future__ import annotations

import re
from typing import Any

KINDS = ("build", "change", "other")
SOURCE = "skill_source"
GITHUB, ONE_REPO, NO_SKILL = "Search GitHub for one", "Search one GitHub repo that I name", "No skill"


def _question(key: str, topic: str, question: str, *options: str, several: bool = False) -> dict[str, Any]:
    return {"id": key, "topic": topic, "question": question, "options": list(options), "several": several}


PEOPLE = _question("people", "people", "Who will use this, and will several people use it at the same moment?",
                   "Only me", "A few people, one at a time", "Several people at the same moment", "Anyone on the internet")
OFTEN = _question("often", "timing", "How often will it run or be used?", "Once", "Now and then", "Every day", "All the time")
STOP = _question("stop", "safety", "What should happen when it stops halfway or gets bad input?",
                 "Start over, there is nothing to lose", "Carry on where it stopped", "Stop and say clearly what went wrong",
                 "Never lose or double anything, whatever happens")
LOOK = _question("look", "taste", "How should it look?", "Bold and catchy", "Calm and simple", "Like what I already have", "Looks don't matter")
KEEP = _question("keep", "safety", "What must stay exactly as it is?", "Nothing, change what you need", "What users see and do",
                 "Saved data and files", "Names and formats that other code uses", several=True)
PROOF = _question("proof", "proof", "How should it be shown that this works?", "Run the tests that exist", "Write new tests",
                  "Show numbers from before and after", "I'll check it myself", several=True)

_VISUAL = re.compile(r"\b(?:web ?sites?|sites?|pages?|homepage|landing|dashboards?|app|ui|ux|frontend|front-end|screens?|portfolio|css|tailwind|component|widget|game)\b", re.I)


def visual(request: str) -> bool:
    return bool(_VISUAL.search(request))


def questions(request: str, kind: str) -> list[dict[str, Any]]:
    """The fixed questions for a job of this kind, without the one about skills."""
    if kind == "build":
        return [PEOPLE, OFTEN, STOP] + ([LOOK] if visual(request) else [])
    return [KEEP, PROOF] if kind == "change" else []


def source_question(skill: dict[str, Any] | None, words: list[str]) -> dict[str, Any]:
    own = [f"Use SkillGate's {skill['id']}"] if skill else []
    about = f"SkillGate's best match is {skill['id']}: {skill['about'][:220]}" if skill else "None of SkillGate's own skills fits this."
    sent = f' A GitHub search sends only these words: "{" ".join(words)}".' if words else ""
    return _question(SOURCE, "skill", f"Which skill should guide the work? {about}{sent}", *own, GITHUB, ONE_REPO, NO_SKILL)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def said(request: str, quote: str) -> bool:
    """True when the quote really is in the request, and is more than a stray word."""
    quote = _plain(quote)
    return len(quote.split()) >= 2 and f" {quote} " in f" {_plain(request)} "
