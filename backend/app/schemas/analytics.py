from pydantic import BaseModel


class TaskStats(BaseModel):
    total: int
    overdue: int
    by_status: dict[str, int]
    by_priority: dict[str, int]


class EmailStats(BaseModel):
    total: int
    unread: int
    spam: int
    unclassified: int
    last_30_days: int
    by_category: dict[str, int]
    by_priority: dict[str, int]
