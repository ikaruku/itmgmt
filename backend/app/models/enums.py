"""Enums for daily activities and projects."""

import enum


class ActivityStatus(str, enum.Enum):
    """Daily activity statuses. UI labels: Started, In Progress, Solved."""

    started = 'started'
    in_progress = 'in_progress'
    solved = 'solved'


ACTIVITY_CLOSED_STATUSES = (ActivityStatus.solved,)


class WorkStatus(str, enum.Enum):
    """Project statuses. UI labels: Accepted, Started, In Progress, Completed, Cancelled."""

    accepted = 'accepted'
    started = 'started'
    in_progress = 'in_progress'
    completed = 'completed'
    cancelled = 'cancelled'


# Statuses that close a project (`closed_at` is filled).
CLOSED_STATUSES = (WorkStatus.completed, WorkStatus.cancelled)


class Priority(str, enum.Enum):
    low = 'low'
    medium = 'medium'
    high = 'high'


CATEGORY_COLORS = ('green', 'teal', 'blue', 'purple', 'amber', 'pink', 'red', 'gray')
