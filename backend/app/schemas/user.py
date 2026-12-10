from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.auth import PASSWORD_MAX_LENGTH, StrongPassword


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)

    @field_validator("full_name")
    @classmethod
    def blank_name_becomes_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    new_password: StrongPassword

    @model_validator(mode="after")
    def new_password_must_differ(self) -> "ChangePasswordRequest":
        if self.new_password == self.current_password:
            raise ValueError("New password must differ from the current password")
        return self
