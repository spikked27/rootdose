"""Bounded, deterministic dose learning for a single container."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Lesson:
    """One verified response after the pot settled."""

    before: float
    after: float
    seconds: int


def next_dose(
    previous: int, lesson: Lesson, target: float, lower: int, upper: int
) -> int:
    """Move by at most two seconds from one confirmed session."""
    rise = lesson.after - lesson.before
    if rise < 2:
        return max(lower, min(upper, previous))
    inferred = lesson.seconds * (target - lesson.before) / rise
    estimate = round(previous * 0.6 + inferred * 0.4)
    return max(lower, min(upper, previous + 2, max(previous - 2, estimate)))


def initial_dose(
    learned: int, current: float, dry_limit: float, target: float, lower: int,
    upper: int,
) -> int:
    """Modestly adjust a learned dose for the amount of dryback."""
    extra = max(0.0, dry_limit - current)
    scale = 1 + min(0.20, extra / (target - dry_limit) * 0.15)
    return max(lower, min(upper, round(learned * scale)))
