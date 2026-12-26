from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from typing import Literal

Status = Literal["available", "partial", "unavailable", "failed", "not_applicable"]
BANDS = ("low detected risk", "moderate", "high", "critical")
WEIGHTS = {"text": 45, "url": 35, "behavior": 20}

def unit(x: float) -> bool:
    return type(x) in (int, float) and isfinite(x) and 0 <= x <= 1

@dataclass(frozen=True)
class Signal:
    status: Status = "not_applicable"
    score: float | None = None
    reason: str = ""

    def __post_init__(self):
        if self.status in ("available", "partial"):
            if not unit(self.score):
                raise ValueError("Invalid detector score")
        elif self.score is not None or self.status not in ("unavailable", "failed", "not_applicable"):
            raise ValueError("Inconsistent signal")

@dataclass(frozen=True)
class Policy:
    escalate: bool = False
    strong: float = .90
    disagreement: float = .60

    def __post_init__(self):
        if (type(self.escalate) is not bool or not unit(self.strong) or self.strong < .8
                or not unit(self.disagreement) or self.disagreement == 0):
            raise ValueError("Invalid risk policy")

@dataclass(frozen=True)
class Decision:
    base: float | None
    index: float | None
    band: str | None
    coverage: tuple[int, int]
    spread: float | None
    conflict: bool
    strong_signals: tuple[str, ...]
    escalation: str | None
    warnings: tuple[str, ...]

def band(score: float) -> str:
    if type(score) not in (int, float) or not 0 <= score <= 100:
        raise ValueError("Invalid index")
    return BANDS[sum(score >= cut for cut in (30, 60, 80))]

def fuse(text: Signal = Signal(), url: Signal = Signal(), behavior: Signal = Signal(),
         policy: Policy = Policy(), warnings: tuple[str, ...] = ()) -> Decision:
    inputs = dict(text=text, url=url, behavior=behavior)
    active = {k: v for k, v in inputs.items() if v.status != "not_applicable"}
    scores = {k: v.score for k, v in active.items() if v.score is not None}
    coverage = (sum(v.status == "available" for v in active.values()), len(active))
    issues = list(warnings)
    issues.extend(f"{k}_{v.status}" for k, v in active.items() if v.status != "available")
    if not scores:
        return Decision(None, None, None, coverage, None, False, (), None, tuple(issues + ["no_evidence"]))
    total = sum(WEIGHTS[k] for k in scores)
    base = float(sum(Decimal(str(v)) * WEIGHTS[k] * 100 for k, v in scores.items()) / total)
    values = [Decimal(str(v)) for v in scores.values()]
    spread = float(max(values) - min(values)) if len(values) > 1 else None
    conflict = spread is not None and spread >= policy.disagreement
    strong = tuple(k for k, v in scores.items() if v >= policy.strong)
    if conflict:
        issues.append("detectors_disagree")
    if strong:
        issues.append("strong_individual_signal")
    index, reason = base, None
    if policy.escalate and "url" in strong and behavior.status == "available" and behavior.score >= .30 and base < 60:
        index, reason = 60., "strong_url_and_behavior"
    if issues and index < 30:
        index = None
        issues.append("low_result_withheld")
    return Decision(base, index, band(index) if index is not None else None, coverage,
                    spread, conflict, strong, reason, tuple(issues))