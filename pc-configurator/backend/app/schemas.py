from typing import Literal, Optional

from pydantic import BaseModel, Field

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class BuildRequest(BaseModel):
    """Минимум от пользователя — budget и purpose; остальное необязательно."""
    budget: int = Field(ge=15_000, le=1_000_000)
    purpose: Literal["gaming", "work", "streaming", "universal", "office"] = "universal"
    resolution: Literal["1080p", "1440p", "2160p"] = "1080p"
    cpu_brand: Literal["any", "intel", "amd"] = "any"
    need_gpu: bool = True
    need_os: bool = False
    need_peripherals: bool = False
    need_wifi: bool = False
    notes: str = Field("", max_length=500)


class RegisterIn(BaseModel):
    email: str = Field(pattern=EMAIL_RE, max_length=200)
    password: str = Field(min_length=6, max_length=128)
    name: str = Field(min_length=1, max_length=60)


class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)


class ProfilePatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    email: Optional[str] = Field(None, pattern=EMAIL_RE, max_length=200)
    avatar: Optional[str] = Field(None, max_length=400_000)   # data:image/jpeg;base64,...


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


class BuildIn(BaseModel):
    summary: str = Field("", max_length=300)
    total_price: float = Field(ge=0)
    budget: Optional[float] = None
    components: list[dict] = Field(max_length=40)
    notes: list[str] = []
