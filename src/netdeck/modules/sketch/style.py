"""Drawing preferences shared by the editor and sketch tools."""

from typing import Annotated, Literal, TypedDict

from pydantic import ConfigDict, Field, with_config

Color = Annotated[
    str, Field(pattern=r"^(transparent|#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8}))$")
]
Arrowhead = Literal[
    "arrow",
    "bar",
    "dot",
    "circle",
    "circle_outline",
    "triangle",
    "triangle_outline",
    "diamond",
    "diamond_outline",
    "crowfoot_one",
    "crowfoot_many",
    "crowfoot_one_or_many",
]


@with_config(ConfigDict(extra="forbid", strict=True))
class Style(TypedDict, total=False):
    """Only properties of new elements. An empty style restores the built-in defaults."""

    strokeColor: Color
    backgroundColor: Color
    fillStyle: Literal["hachure", "cross-hatch", "solid", "zigzag"]
    strokeWidth: Annotated[float, Field(gt=0, le=100)]
    strokeStyle: Literal["solid", "dashed", "dotted"]
    roughness: Literal[0, 1, 2]
    opacity: Annotated[int, Field(ge=0, le=100)]
    fontFamily: Literal[1, 2, 3, 5, 6, 7, 8, 9]
    fontSize: Annotated[float, Field(gt=0, le=1000)]
    roundness: Literal["sharp", "round"]
    startArrowhead: Arrowhead | None
    endArrowhead: Arrowhead | None
