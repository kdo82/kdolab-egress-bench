"""Retry decisions shared by all delivery stages."""
from dataclasses import dataclass

from app import config


@dataclass(frozen=True)
class RetryPolicy:
    """Immediate retries for transient statuses, limited per stage."""
    max_retries: int = config.MAX_RETRIES
    statuses: frozenset = config.RETRYABLE

    def __post_init__(self):
        if self.max_retries < 0:
            raise ValueError("max_retries must not be negative")

    def is_transient(self, status):
        return status in self.statuses

    def allows(self, status, used):
        """Return whether another attempt is allowed after `used` retries."""
        return self.is_transient(status) and used < self.max_retries


DEFAULT_POLICY = RetryPolicy()


class RetryBudget:
    """Count the retries of one stage against a policy."""

    def __init__(self, policy=DEFAULT_POLICY):
        self.policy = policy
        self.used = 0

    @property
    def remaining(self):
        return self.policy.max_retries - self.used

    def take(self, status):
        """Consume one retry if the status and the budget allow it."""
        if not self.policy.allows(status, self.used):
            return False
        self.used += 1
        return True
