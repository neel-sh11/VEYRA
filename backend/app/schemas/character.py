import ipaddress
from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, HttpUrl, field_validator

BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}


def _validate_avatar_url(value: HttpUrl | None) -> HttpUrl | None:
    if value is None:
        return None
    parsed = urlparse(str(value))
    if parsed.scheme != "https":
        raise ValueError("Avatar URL must use https")
    host = (parsed.hostname or "").lower()
    if not host or host in BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Avatar URL host is not allowed")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("Avatar URL cannot point to a private IP")
    except ValueError as exc:
        if "Avatar URL" in str(exc):
            raise
    return value


class CharacterBase(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    avatar_url: HttpUrl | None = None
    short_description: str = Field(min_length=10, max_length=300)
    long_description: str = Field(default="", max_length=5000)
    personality: str = Field(min_length=10, max_length=5000)
    background: str = Field(min_length=10, max_length=5000)
    speaking_style: str = Field(min_length=5, max_length=3000)
    greeting: str = Field(min_length=1, max_length=2000)
    example_dialogue: str = Field(default="", max_length=5000)
    system_instructions: str = Field(default="", max_length=5000)
    category: str | None = Field(default=None, max_length=80)
    tags: str = Field(default="", max_length=500)
    visibility: Literal["private", "public", "unlisted"] = "private"

    @field_validator("name", "short_description", "personality", "background", "speaking_style", "greeting")
    @classmethod
    def trim_required(cls, value: str) -> str:
        return value.strip()

    @field_validator("avatar_url")
    @classmethod
    def check_avatar(cls, value: HttpUrl | None) -> HttpUrl | None:
        return _validate_avatar_url(value)


class CharacterCreate(CharacterBase):
    pass


class CharacterUpdate(CharacterBase):
    pass


class CharacterPublicResponse(BaseModel):
    id: int
    owner_id: int | None
    slug: str | None
    name: str
    avatar_url: str | None
    short_description: str
    long_description: str
    personality: str
    background: str
    speaking_style: str
    greeting: str
    category: str | None
    tags: str
    visibility: Literal["private", "public", "unlisted"]
    conversation_count: int = 0
    is_favorited: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CharacterDetailResponse(CharacterPublicResponse):
    example_dialogue: str
    system_instructions: str
