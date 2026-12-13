"""سجل العناصر: نفس أسماء `type` بتاعة سطر الأوامر، ومعاها مدخلات كل دالة ومثال جاهز."""
from __future__ import annotations

import inspect
import json
from functools import lru_cache
from pathlib import Path

from aci318 import check_pt_punching, check_pt_section, design_pt_floor
from ecp203.__main__ import FUNCS as ECP_FUNCS

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"

ACI_FUNCS = {"pt_section": check_pt_section, "pt_punching": check_pt_punching, "floor_pt": design_pt_floor}
FUNCS = {**ECP_FUNCS, **ACI_FUNCS}


class InputError(ValueError):
    """مدخلات ناقصة أو زيادة أو قيمها مش صالحة للحساب."""


def code_of(kind: str) -> str:
    return "ACI 318-19" if kind in ACI_FUNCS else "ECP 203-2020"


@lru_cache(maxsize=None)
def describe(kind: str) -> dict:
    func = FUNCS[kind]
    params = []
    for p in inspect.signature(func).parameters.values():
        required = p.default is inspect.Parameter.empty
        params.append({"name": p.name, "required": required, "default": None if required else p.default})
    example = None
    path = EXAMPLES_DIR / f"{kind}.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            example = {k: v for k, v in data.items() if k != "_comment"}
    doc = (inspect.getdoc(func) or "").strip().splitlines()
    return {"type": kind, "code": code_of(kind), "function": func.__name__,
            "summary": doc[0] if doc else "", "params": params, "example": example}


def run(kind: str, data: dict):
    """شغّل دالة التصميم بعد التأكد من أسماء المدخلات. بيرجع Report."""
    if kind not in FUNCS:
        raise KeyError(kind)
    func = FUNCS[kind]
    data = {k: v for k, v in data.items() if k not in ("type", "_comment")}
    try:
        inspect.signature(func).bind(**data)
    except TypeError as exc:
        raise InputError(f"مدخلات {kind} غير صحيحة: {exc}") from exc
    try:
        return func(**data)
    except (ArithmeticError, ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
        raise InputError(f"تعذر حساب {kind} بالقيم دي: {type(exc).__name__}: {exc}") from exc
