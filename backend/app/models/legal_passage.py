import uuid
from datetime import date

from sqlalchemy import Computed, Date, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

SEARCH = "setweight(to_tsvector('simple', heading), 'A') || setweight(to_tsvector('simple', text), 'D')"


class LegalPassage(Base):
    __tablename__ = "legal_passages"
    __table_args__ = (Index("ix_legal_passages_search", "search", postgresql_using="gin"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source: Mapped[str] = mapped_column(String(255))
    number: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), index=True)
    article: Mapped[str] = mapped_column(String(64))
    part: Mapped[int] = mapped_column(Integer, default=1)
    heading: Mapped[str] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    checked_on: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(String(255))
    search: Mapped[str] = mapped_column(TSVECTOR, Computed(SEARCH, persisted=True))
