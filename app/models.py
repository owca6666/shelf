"""Input validation shared by the API and the importer."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import domain
from .links import is_web_url

MediaType = Literal["light_novel", "manga", "other", "audiobook"]
SeriesStatus = Literal["ongoing", "completed", "hiatus", "dropped"]
Ownership = Literal["owned", "preorder", "wishlist", "missing"]
Format = Literal["physical", "digital"]


class Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class SeriesIn(Base):
    title: str = Field(min_length=1, max_length=300)
    media_type: MediaType = "manga"
    status: SeriesStatus = "ongoing"
    publisher: str = Field("", max_length=200)
    author: str = Field("", max_length=300)
    demographic: str = Field("", max_length=200)
    notes: str = Field("", max_length=10_000)
    total_volumes: int | None = Field(None, ge=1, le=2000)
    auto_update: bool = True

    @field_validator("media_type", mode="before")
    @classmethod
    def _book(cls, v):
        return "other" if v in ("book", "novel") else v

    @field_validator("total_volumes", mode="before")
    @classmethod
    def _blank_total(cls, v):
        return None if v == "" else v


class VolumeIn(Base):
    number_milli: int = Field(ge=0, le=domain.MAX_NUMBER * 1000 + 999)
    title: str = Field("", max_length=300)
    narrator: str = Field("", max_length=300)
    side_story: bool = False
    format: Format = "physical"
    status: Ownership = "owned"
    isbn13: str | None = None
    isbn10: str | None = None
    asin: str | None = None
    release_date: date | None = None
    purchase_date: date | None = None
    price_paid: int | None = Field(None, ge=0, le=10**9, strict=True)
    rrp: int | None = Field(None, ge=0, le=10**9, strict=True)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    purchased_from: str = Field("", max_length=200)
    store_urls: dict[str, str] = Field(default_factory=dict)
    notes: str = Field("", max_length=10_000)

    @field_validator("isbn13", "isbn10", "asin", "release_date", "purchase_date", mode="before")
    @classmethod
    def _blank(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("isbn13")
    @classmethod
    def _isbn13(cls, v):
        if v is None:
            return None
        s = domain.clean_isbn(v)
        if domain.valid10(s):
            return domain.to13(s)
        if not domain.valid13(s):
            raise ValueError("That ISBN is not valid. Check for a mistyped digit")
        return s

    @field_validator("isbn10")
    @classmethod
    def _isbn10(cls, v):
        if v is None:
            return None
        s = domain.clean_isbn(v)
        if not domain.valid10(s):
            raise ValueError("That ISBN-10 is not valid. Check for a mistyped digit")
        return s

    @field_validator("asin")
    @classmethod
    def _asin(cls, v):
        if v is None:
            return None
        s = v.strip().upper()
        if len(s) != 10 or not (s.isascii() and s.isalnum()):
            raise ValueError("An ASIN is 10 letters and digits")
        return s

    @field_validator("store_urls")
    @classmethod
    def _urls(cls, v):
        out = {k: u.strip() for k, u in v.items() if u and u.strip()}
        if any(not is_web_url(u) or len(u) > 2000 for u in out.values()):
            raise ValueError("Store links must start with http:// or https://")
        return out

    @model_validator(mode="after")
    def _pair_isbns(self):
        # Keep both forms in step; the 13-digit one wins.
        if self.isbn13:
            self.isbn10 = domain.to10(self.isbn13)
        elif self.isbn10:
            self.isbn13 = domain.to13(self.isbn10)
        return self
