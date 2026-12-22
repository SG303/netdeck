"""Shared defaults for local reports. Saved versions hold their own copy."""

import base64
import io
from typing import Annotated

from fastapi import Request
from pydantic import BaseModel, Field, StringConstraints, field_validator

Text = Annotated[str, StringConstraints(max_length=500)]


class Brand(BaseModel):
    company: Text = ""
    technician: Text = ""
    footer: Text = ""
    logo: str = Field(default="", max_length=1_500_000)

    @field_validator("logo")
    @classmethod
    def validate_logo(cls, value: str) -> str:
        if not value:
            return ""
        from PIL import Image

        try:
            prefix, encoded = value.split(",", 1)
            if prefix not in {"data:image/png;base64", "data:image/jpeg;base64"}:
                raise ValueError
            with Image.open(
                io.BytesIO(base64.b64decode(encoded, validate=True)), formats=["PNG", "JPEG"]
            ) as image:
                if image.width > 2400 or image.height > 2400:
                    raise ValueError
                image.load()
        except (ValueError, OSError, Image.DecompressionBombError) as exc:
            raise ValueError("Invalid logo") from exc
        return value


def defaults(settings):
    return Brand.model_validate(settings.get("report.brand") or settings.get("mac.brand") or {})


def brand(request: Request):
    return defaults(request.app.state.core.settings)


def save_brand(request: Request, brand: Brand):
    request.app.state.core.settings.set("report.brand", brand.model_dump())
    return brand
