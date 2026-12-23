"""Internal log of assistant runs. Nothing in here is sent to a partner."""
import csv
import io
import time
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

from app import config

RUNNING = "running"
FINISHED = "finished"
FAILED = "failed"

SUCCEEDED = "succeeded"
REJECTED = "rejected"
ERRORED = "errored"

COLUMNS = ("order_id", "state", "calls", "rejected", "errored", "elapsed_ms")


@dataclass(frozen=True)
class Step:
    """One tool call. `detail` may quote requests, responses and arguments."""
    tool: str
    result: str
    code: str = ""
    detail: str = ""


@dataclass
class Run:
    """What the assistant did for one order."""
    order_id: str
    headline: str
    hints: tuple[str, ...] = ()
    state: str = RUNNING
    steps: list[Step] = field(default_factory=list)
    started: float = field(default_factory=time.monotonic)
    elapsed_ms: int = 0

    def count(self, tool, accepted):
        """Record a call that returned normally."""
        self.steps.append(Step(tool, SUCCEEDED if accepted else REJECTED))

    def fail(self, tool, code, detail):
        """Record a call that raised, with its full internal detail."""
        self.steps.append(Step(tool, ERRORED, code, detail))

    def close(self, state):
        self.state = state
        self.elapsed_ms = round((time.monotonic() - self.started) * 1000)

    def total(self, result=None):
        """Count all steps, or those with one result."""
        return sum(result is None or step.result == result for step in self.steps)

    @property
    def failures(self):
        return [step for step in self.steps if step.result == ERRORED]

    @property
    def rejection_rate(self):
        return self.total(REJECTED) / self.total() if self.steps else 0.0

    def row(self):
        """Return one line of the run overview."""
        return dict(zip(COLUMNS, (self.order_id, self.state, self.total(),
                                  self.total(REJECTED), self.total(ERRORED),
                                  self.elapsed_ms)))


class RunLog:
    """Bounded in-memory log. Order IDs repeat across tenants."""

    def __init__(self, size=config.RUN_LOG_SIZE):
        self.size = size
        self.runs = OrderedDict()

    @staticmethod
    def _key(order):
        return order.context.tenant_id, order.order_id

    def open(self, order, headline, hints=()):
        """Start a run, replacing one from an earlier delivery of the order."""
        run = Run(order.order_id, headline, tuple(hints))
        self.runs[self._key(order)] = run
        self.runs.move_to_end(self._key(order))
        while len(self.runs) > self.size:
            self.runs.popitem(last=False)
        return run

    def get(self, order):
        return self.runs.get(self._key(order))

    def states(self):
        """Count runs per state."""
        return dict(Counter(run.state for run in self.runs.values()))

    def slowest(self, count=10):
        """Return the finished runs that took the longest."""
        done = [run for run in self.runs.values() if run.state != RUNNING]
        return sorted(done, key=lambda run: run.elapsed_ms, reverse=True)[:count]

    def prune(self, max_age_seconds):
        """Drop closed runs that started too long ago and return their number."""
        limit = time.monotonic() - max_age_seconds
        old = [key for key, run in self.runs.items()
               if run.state != RUNNING and run.started < limit]
        for key in old:
            del self.runs[key]
        return len(old)

    def export_csv(self, state=None):
        """Return the overview as CSV text, optionally for one state."""
        output = io.StringIO()
        writer = csv.DictWriter(output, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(run.row() for run in self.runs.values()
                         if state is None or run.state == state)
        return output.getvalue()
