from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    character_id: int = Field(gt=0)
    conversation_id: int | None = Field(default=None, gt=0)
    message: str = Field(min_length=1, max_length=6000)
    request_id: str = Field(min_length=8, max_length=80)
    retry_message_id: int | None = Field(default=None, gt=0)
    model: str | None = Field(default=None, max_length=100)
    user_local_time: str | None = Field(default=None, max_length=120)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty")
        return value

    @field_validator("user_local_time")
    @classmethod
    def clean_user_local_time(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class MessageUpdateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=6000)

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty")
        return value


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    model: str | None
    status: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationSummary(BaseModel):
    id: int
    character_id: int
    character_name: str | None = None
    character_avatar_url: str | None = None
    title: str
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None
    is_archived: bool

    model_config = {"from_attributes": True}


class ConversationResponse(ConversationSummary):
    summary: str | None
    has_more_messages: bool = False
    messages: list[MessageResponse]


class MessagePageResponse(BaseModel):
    messages: list[MessageResponse]
    has_more: bool
    next_before_id: int | None = None
