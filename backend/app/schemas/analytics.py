from pydantic import BaseModel


class EmailStats(BaseModel):
    total: int
    unread: int
    spam: int
    unclassified: int
    last_30_days: int
    by_category: dict[str, int]
    by_priority: dict[str, int]
