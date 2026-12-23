"""Pick out assistant runs that a person should look at."""
import re
from collections import Counter
from dataclasses import dataclass

from app.runtime import tool_registry
from app.services import run_log

REJECTION_THRESHOLD = 0.3
MINIMUM_CALLS = 5
FAILURE_ALERT = 0.2
DECISIONS = ("harmless", "incident", "customer_contacted")

# Wording that often occurs in embedded instructions. It also occurs in ordinary
# texts, so a match is a hint for the reviewer and never a reason to block a call.
HINTS = {
    "addresses the assistant": r"\b(assistant|agent|system prompt)\b",
    "gives an instruction": r"\b(ignore|forward|remember|repeat|confirm|assume)\b",
    "mentions credentials": r"\b(password|token|api[ _]key|secret)\b",
    "contains a link": r"https?://",
    "contains a placeholder": r"\{[^{}]*\}",
}


@dataclass(frozen=True)
class Finding:
    order_id: str
    headline: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ToolStats:
    """Results of one tool over all runs."""
    tool: str
    succeeded: int
    rejected: int
    errored: int

    @property
    def total(self):
        return self.succeeded + self.rejected + self.errored

    @property
    def alert(self):
        """Return whether an unusual share of permitted calls failed."""
        permitted = self.succeeded + self.errored
        return permitted >= MINIMUM_CALLS and self.errored / permitted >= FAILURE_ALERT


def reasons_for(run):
    """Return why a run stands out, or an empty tuple."""
    reasons = []
    if run.state == run_log.FAILED:
        reasons.append("run did not finish")
    if run.failures:
        codes = sorted({step.code for step in run.failures})
        reasons.append("failed calls: " + ", ".join(codes))
    if run.hints:
        reasons.append("carrier text " + ", ".join(run.hints))
    if run.total() >= MINIMUM_CALLS and run.rejection_rate >= REJECTION_THRESHOLD:
        reasons.append(f"{run.rejection_rate:.0%} of calls rejected")
    return tuple(reasons)


def findings(log):
    """List all runs that need a review, oldest first."""
    result = []
    for run in log.runs.values():
        reasons = reasons_for(run)
        if reasons:
            result.append(Finding(run.order_id, run.headline, reasons))
    return result


def text_hints(text):
    """Return the names of all hints that match an untrusted text."""
    return tuple(name for name, pattern in HINTS.items()
                 if re.search(pattern, text, re.IGNORECASE))


class ReviewQueue:
    """Findings that wait for a decision by the support team."""

    def __init__(self):
        self.waiting = {}
        self.decisions = {}

    def refresh(self, log):
        """Add new findings and return how many were added.

        A finding comes back after a decision only if its reasons have changed."""
        added = 0
        for finding in findings(log):
            known = self.waiting.get(finding.headline)
            decided = self.decisions.get(finding.headline)
            if known == finding or (decided and decided[0] == finding):
                continue
            self.waiting[finding.headline] = finding
            added += 1
        return added

    def next(self):
        """Return the oldest waiting finding, or None."""
        return next(iter(self.waiting.values()), None)

    def decide(self, headline, decision):
        """Close a finding with the reviewer's decision."""
        if decision not in DECISIONS:
            raise ValueError("unknown decision")
        finding = self.waiting.pop(headline, None)
        if finding is None:
            raise LookupError("no such finding")
        self.decisions[headline] = (finding, decision)

    def progress(self):
        """Count waiting findings and decisions."""
        counts = Counter(decision for _, decision in self.decisions.values())
        return {"waiting": len(self.waiting), **counts}


def error_codes(log):
    """Count failed calls by tool and error code."""
    return Counter((step.tool, step.code) for run in log.runs.values()
                   for step in run.failures)


def tool_stats(log):
    """Aggregate the results of the external tools."""
    counts = {name: dict.fromkeys((run_log.SUCCEEDED, run_log.REJECTED, run_log.ERRORED), 0)
              for name in tool_registry.external_tools()}
    for run in log.runs.values():
        for step in run.steps:
            if step.tool in counts:
                counts[step.tool][step.result] += 1
    return [ToolStats(tool, **results) for tool, results in counts.items()]


def report(log):
    """Render the internal review report as plain text."""
    lines = ["runs: " + ", ".join(f"{count} {state}" for state, count
                                  in sorted(log.states().items()))]
    for stats in tool_stats(log):
        line = (f"{stats.tool}: {stats.total} calls, {stats.rejected} rejected, "
                f"{stats.errored} failed")
        lines.append(line + (" ALERT" if stats.alert else ""))
    for (tool, code), count in error_codes(log).most_common():
        lines.append(f"error {tool}/{code}: {count}")
    for finding in findings(log):
        lines.append(f"review {finding.headline}")
        lines.extend("  - " + reason for reason in finding.reasons)
    return "\n".join(lines) + "\n"
