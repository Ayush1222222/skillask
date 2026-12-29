"""Does the user lay out how to analyse data? Then one sentence asks Claude to check that the method fits."""
from __future__ import annotations

import re

METHOD_NOTE = "Make sure the method fits the data. If it doesn't, use a better one and say why."
_ANALYSIS = re.compile(
    r"\b(?:correlat\w*|regress\w*|averag\w*|mean|median|adf|stationar\w*|t[\s-]?test|anova|chi[\s-]?squared?|p[\s-]?values?|slope|trend\s*line|"
    r"forecast\w*|estimat\w*|standard\s+deviation|variance|cluster\w*|k[\s-]?means|pca|significan\w*|percentiles?|moving\s+average|"
    r"fit\s+an?\b|hypothesis|statistic\w*|time\s+series|growth\s+rate|arima|differenc(?:e|ing)\s+(?:method|the\s+series))\b", re.I)
_NUMBERED = re.compile(r"(?:^|\s)(?:step\s*)?[1-9][.):]\s+\S", re.I)
_THEN = re.compile(r"\b(?:then|after\s+that|next|finally|afterwards)\b", re.I)
_STEP_VERB = re.compile(
    r"(?:^|[.!?;:,\n]\s*|\b(?:then|and|first|next|finally|after\s+that|that|please|to|you)[,\s]+|\d[.):]\s+)"
    r"(?:do|run|take|calculate|compute|work\s+out|find|fit|use|test|check|apply|compare|sort|subtract|divide|multiply|average|group|remove|estimate|plot|correlate|regress)\b", re.I)


def gives_method_steps(prompt: str) -> bool:
    """The user lays out how to analyse data, in two or more steps. Steps can hide a method that does not fit."""
    text = prompt[:6000]
    if not _ANALYSIS.search(text) or len(_STEP_VERB.findall(text)) < 2:
        return False
    return bool(_THEN.search(text)) or len(_NUMBERED.findall(text)) >= 2 or len(_ANALYSIS.findall(text)) >= 2
