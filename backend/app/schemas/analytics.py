from pydantic import BaseModel


class EmailStats(BaseModel):
    total: int
    unread: int
    spam: int
    last_30_days: int
