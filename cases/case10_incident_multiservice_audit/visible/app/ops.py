"""Operator reports about the worker, shown on the internal status page."""
import csv
import io
from collections import Counter
from dataclasses import dataclass

from app import config, repository

REPORT_COLUMNS = ("delivery_id", "order_id", "state", "last_stage", "last_status", "retries")
DEGRADED_SHARE = 0.05
DOWN_SHARE = 0.5
MINIMUM_SAMPLE = 20


@dataclass(frozen=True)
class StageStats:
    """Aggregated results of one stage over all known deliveries."""
    stage: str
    total: int
    accepted: int
    retried: int
    redirected: int
    status_codes: dict[int, int]

    @property
    def acceptance_rate(self):
        return self.accepted / self.total if self.total else 1.0


@dataclass(frozen=True)
class Health:
    level: str
    reasons: tuple[str, ...] = ()

    @property
    def ok(self):
        return self.level == "ok"


def stage_stats(ledger, stage):
    """Summarize one stage for the status page."""
    results = [result for record in ledger.records.values()
               for result in record.stages if result.stage == stage]
    return StageStats(
        stage=stage,
        total=len(results),
        accepted=sum(result.status_code == config.ACCEPTED for result in results),
        retried=sum(result.retries > 0 for result in results),
        redirected=sum(result.redirected for result in results),
        status_codes=dict(Counter(result.status_code for result in results)),
    )


def health(ledger):
    """Grade the worker by its share of unsuccessful deliveries.

    Small samples are always reported as ok, since one refusal would dominate."""
    summary = ledger.summary()
    finished = sum(count for state, count in summary.items()
                   if state != repository.IN_PROGRESS)
    if finished < MINIMUM_SAMPLE:
        return Health("ok")
    level, reasons = "ok", []
    for state in (repository.FAILED, repository.DEAD_LETTERED):
        share = summary.get(state, 0) / finished
        if share >= DOWN_SHARE:
            level = "down"
        elif share >= DEGRADED_SHARE and level == "ok":
            level = "degraded"
        if share >= DEGRADED_SHARE:
            reasons.append(f"{share:.0%} of deliveries are {state}")
    return Health(level, tuple(reasons))


def export_csv(ledger, state=None):
    """Return the delivery report as CSV text for the support team."""
    output = io.StringIO()
    writer = csv.DictWriter(output, REPORT_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(ledger.report(state))
    return output.getvalue()


def _format(rows):
    """Align rows of text in columns."""
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip()
                     for row in rows)


def status_page(ledger, quotes):
    """Render the plain text status page."""
    result = health(ledger)
    lines = ["worker: " + result.level]
    lines.extend("  - " + reason for reason in result.reasons)
    rows = [("stage", "total", "accepted", "retried", "redirected")]
    for stage in (config.STAGE_SHIPPING, config.STAGE_WEBHOOK):
        stats = stage_stats(ledger, stage)
        rows.append((stage, str(stats.total), f"{stats.acceptance_rate:.0%}",
                     str(stats.retried), str(stats.redirected)))
    lines.append(_format(rows))
    cache = quotes.stats()
    lines.append(f"quotes: {cache['size']} cached, {cache['hits']} hits, "
                 f"{cache['misses']} misses")
    return "\n".join(lines) + "\n"


def requeue_refused(ledger, replays, bus, status_codes=config.RETRYABLE):
    """Queue refused deliveries again once a partner outage is over.

    Only deliveries whose last stage ended with one of the status codes are
    selected. Other refusals need a correction of the order first."""
    queued = []
    for row in ledger.report(repository.DEAD_LETTERED):
        if row["last_status"] in status_codes and replays.requeue(row["delivery_id"], bus):
            queued.append(row["delivery_id"])
    return queued
