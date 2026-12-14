from pydantic import BaseModel, Field


class CsvImportRequest(BaseModel):
    content: str = Field(max_length=1_100_000)
    dry_run: bool = False


class RowErrorRead(BaseModel):
    row: int
    message: str


class CsvImportResult(BaseModel):
    created: int
    updated: int
    errors: list[RowErrorRead]
    dry_run: bool
