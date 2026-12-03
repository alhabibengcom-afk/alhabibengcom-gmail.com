"""وصف حقول الإدخال لكل عنصر ولإعدادات المشروع (من غير أي اعتماد على Qt).

الواجهة بتبني النماذج من هنا، والاختبارات بتختبرها من غير شاشة.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from ..rebar import STANDARD_DIAMETERS


@dataclass(frozen=True)
class Field:
    key: str                 # مسار بالنقط، زي "bottom.dia_x"
    ar: str
    en: str
    kind: str = "float"      # float / int / dia / bool / text / choice
    default: Any = None
    unit: str = ""
    group: str | None = None  # حقول اختيارية بتظهر لما المجموعة تتفعل (زي الشبكة العلوية)
    decimals: int = 2
    minimum: float = 0.0
    maximum: float = 1e6
    choices: tuple = ()


# المجموعات الاختيارية: اسم المجموعة = أول جزء في مسار الحقول بتاعتها
GROUPS = {
    "top": ("شبكة / حديد علوي", "Top mesh / top bars"),
}

_MESH_BOTTOM = lambda d, s: [  # noqa: E731
    Field("bottom.dia_x", "قطر السفلي X", "Bottom Ø X", "dia", d, "mm"),
    Field("bottom.s_x", "مسافة السفلي X", "Bottom spacing X", "float", s, "mm", decimals=0, minimum=50),
    Field("bottom.dia_y", "قطر السفلي Y", "Bottom Ø Y", "dia", d, "mm"),
    Field("bottom.s_y", "مسافة السفلي Y", "Bottom spacing Y", "float", s, "mm", decimals=0, minimum=50),
]
_MESH_TOP = lambda d, s: [  # noqa: E731
    Field("top.dia_x", "قطر العلوي X", "Top Ø X", "dia", d, "mm", group="top"),
    Field("top.s_x", "مسافة العلوي X", "Top spacing X", "float", s, "mm", group="top", decimals=0, minimum=50),
    Field("top.dia_y", "قطر العلوي Y", "Top Ø Y", "dia", d, "mm", group="top"),
    Field("top.s_y", "مسافة العلوي Y", "Top spacing Y", "float", s, "mm", group="top", decimals=0, minimum=50),
]
_COUNT = Field("count", "العدد", "Count", "int", 1, minimum=1)

ELEMENT_FIELDS: dict[str, list[Field]] = {
    "footing": [
        _COUNT,
        Field("L", "الطول L", "Length L", "float", 2.0, "m", minimum=0.1),
        Field("B", "العرض B", "Width B", "float", 2.0, "m", minimum=0.1),
        Field("H", "السمك H", "Depth H", "float", 0.6, "m", minimum=0.1),
        Field("pc_thickness", "سمك الخرسانة العادية", "Blinding thickness", "float", 0.10, "m"),
        Field("pc_projection", "بروز الخرسانة العادية", "Blinding projection", "float", 0.10, "m"),
        *_MESH_BOTTOM(16, 150),
        *_MESH_TOP(12, 200),
    ],
    "column": [
        _COUNT,
        Field("b", "العرض b", "Width b", "float", 0.25, "m", minimum=0.1),
        Field("t", "الطول t", "Depth t", "float", 0.50, "m", minimum=0.1),
        Field("height", "الارتفاع", "Height", "float", 3.0, "m", minimum=0.1),
        Field("bottom_extension", "امتداد سفلي في القاعدة", "Bottom extension", "float", 0.0, "m"),
        Field("top_floor", "آخر دور (جنش بدل وصلة)", "Top floor (hook, no lap)", "bool", False),
        Field("bars.n", "عدد الأسياخ الرأسية", "No. of vertical bars", "int", 8, minimum=4),
        Field("bars.dia", "قطر الأسياخ الرأسية", "Vertical bar Ø", "dia", 16, "mm"),
        Field("stirrups.dia", "قطر الكانات", "Tie Ø", "dia", 8, "mm"),
        Field("stirrups.s", "مسافة الكانات", "Tie spacing", "float", 150, "mm", decimals=0, minimum=50),
    ],
    "beam": [
        _COUNT,
        Field("b", "العرض b", "Width b", "float", 0.25, "m", minimum=0.1),
        Field("h", "العمق الكلي h", "Total depth h", "float", 0.60, "m", minimum=0.1),
        Field("length", "البحر الصافي", "Clear span", "float", 4.0, "m", minimum=0.1),
        Field("slab_thickness", "سمك البلاطة", "Slab thickness", "float", 0.12, "m"),
        Field("support_width", "عرض الركيزة", "Support width", "float", 0.30, "m", minimum=0.1),
        Field("bottom.n", "عدد الأسياخ السفلية", "No. of bottom bars", "int", 3, minimum=2),
        Field("bottom.dia", "قطر الأسياخ السفلية", "Bottom bar Ø", "dia", 16, "mm"),
        Field("top.n", "عدد الأسياخ العلوية", "No. of top bars", "int", 2, group="top", minimum=2),
        Field("top.dia", "قطر الأسياخ العلوية", "Top bar Ø", "dia", 12, "mm", group="top"),
        Field("stirrups.dia", "قطر الكانات", "Stirrup Ø", "dia", 8, "mm"),
        Field("stirrups.s", "مسافة الكانات", "Stirrup spacing", "float", 150, "mm", decimals=0, minimum=50),
    ],
    "slab": [
        _COUNT,
        Field("lx", "البعد X", "Length X", "float", 5.0, "m", minimum=0.1),
        Field("ly", "البعد Y", "Length Y", "float", 4.0, "m", minimum=0.1),
        Field("thickness", "السمك", "Thickness", "float", 0.14, "m", minimum=0.05),
        Field("end_hooks", "جنش في أطراف الأسياخ", "End hooks", "bool", True),
        Field("edge_formwork", "شدات حواف", "Edge formwork", "bool", False),
        *_MESH_BOTTOM(10, 150),
        *_MESH_TOP(10, 200),
    ],
}

# المجموعات اللي بتتفعل تلقائياً في العنصر الجديد
DEFAULT_GROUPS = {"footing": set(), "column": set(), "beam": {"top"}, "slab": set()}

NAME_PREFIX = {"footing": "F", "column": "C", "beam": "B", "slab": "S"}

PROJECT_FIELDS: list[Field] = [
    Field("name", "اسم المشروع", "Project name", "text", "مشروع جديد"),
    Field("code", "الكود", "Design code", "choice", "ECP", choices=(("ECP", "ECP 203-2020"), ("ACI", "ACI 318-19"))),
    Field("concrete_strength", "مقاومة الخرسانة (fcu / f′c)", "Concrete strength (fcu / f′c)", "float", 30, "N/mm²",
          decimals=0, minimum=10, maximum=100),
    Field("fy", "إجهاد خضوع الحديد fy", "Steel yield fy", "float", 400, "N/mm²", decimals=0, minimum=200,
          maximum=700),
    Field("stock_length", "طول السيخ التجاري", "Stock bar length", "float", 12, "m", decimals=1, minimum=6,
          maximum=18),
    Field("lap_override", "الوصلة كمضاعف للقطر (0 = من الكود)", "Lap as × Ø (0 = from code)", "float", 0, "Ø",
          decimals=0, maximum=100),
    Field("covers.footing", "غطاء القواعد", "Cover — footings", "float", 75, "mm", decimals=0, minimum=10),
    Field("covers.column", "غطاء الأعمدة", "Cover — columns", "float", 40, "mm", decimals=0, minimum=10),
    Field("covers.beam", "غطاء الكمرات", "Cover — beams", "float", 30, "mm", decimals=0, minimum=10),
    Field("covers.slab", "غطاء البلاطات", "Cover — slabs", "float", 25, "mm", decimals=0, minimum=10),
    Field("waste.concrete", "هالك الخرسانة", "Concrete waste", "float", 0, "%", decimals=1, maximum=50),
    Field("waste.formwork", "هالك الشدات", "Formwork waste", "float", 0, "%", decimals=1, maximum=50),
    Field("waste.steel", "هالك الحديد", "Steel waste", "float", 0, "%", decimals=1, maximum=50),
]

DIAMETERS = STANDARD_DIAMETERS


# ------------------------------------------------------------------ مسارات

def get_path(d: dict, path: str, default=None):
    cur: Any = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def set_path(d: dict, path: str, value) -> None:
    parts = path.split(".")
    cur = d
    for part in parts[:-1]:
        if not isinstance(cur.get(part), dict):
            cur[part] = {}
        cur = cur[part]
    cur[parts[-1]] = value


# ------------------------------------------------------------------ إنشاء

def unique_name(kind: str, existing: list[str]) -> str:
    prefix = NAME_PREFIX[kind]
    i = 1
    while f"{prefix}{i}" in existing:
        i += 1
    return f"{prefix}{i}"


def new_element(kind: str, existing_names: list[str]) -> dict:
    el: dict = {"type": kind, "name": unique_name(kind, existing_names)}
    for f in ELEMENT_FIELDS[kind]:
        if f.group and f.group not in DEFAULT_GROUPS[kind]:
            continue
        set_path(el, f.key, f.default)
    return el


def new_project() -> dict:
    p: dict = {"elements": []}
    for f in PROJECT_FIELDS:
        set_path(p, f.key, f.default)
    return p


def group_enabled(el: dict, group: str) -> bool:
    return bool(el.get(group))


def set_group(el: dict, group: str, enabled: bool) -> None:
    """تفعيل مجموعة بقيمها الافتراضية، أو إلغاؤها بحذفها من العنصر."""
    if not enabled:
        el.pop(group, None)
        return
    if el.get(group):
        return
    for f in ELEMENT_FIELDS[el["type"]]:
        if f.group == group:
            set_path(el, f.key, f.default)


def duplicate_element(el: dict, existing_names: list[str]) -> dict:
    new = copy.deepcopy(el)
    new["name"] = unique_name(el["type"], existing_names)
    return new
