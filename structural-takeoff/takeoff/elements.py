"""العناصر الإنشائية وحساب كمياتها: خرسانة، شدات، وأسياخ الحديد.

الأبعاد بالمتر، والقطر والمسافات والغطاء بالمليمتر.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .codes import CodeRules
from .rebar import BarItem, count_by_spacing

ELEMENT_TYPES = {
    "footing": "قواعد منفصلة",
    "column": "أعمدة",
    "beam": "كمرات",
    "slab": "بلاطات مصمتة",
}


@dataclass
class Quantity:
    key: str          # rc / pc / form / form_pc
    description: str
    unit: str
    value: float


@dataclass
class ElementResult:
    name: str
    kind: str
    count: int
    quantities: list[Quantity] = field(default_factory=list)
    bars: list[BarItem] = field(default_factory=list)

    def qty(self, key: str) -> float:
        return sum(q.value for q in self.quantities if q.key == key)


@dataclass
class Settings:
    rules: CodeRules
    stock_length: float = 12.0
    covers: dict[str, float] = field(default_factory=lambda: {
        "footing": 75.0, "column": 40.0, "beam": 30.0, "slab": 25.0})


# ------------------------------------------------------------------ أدوات

def _num(d: dict, key: str, name: str, default=None, positive=True) -> float:
    if key not in d or d[key] is None:
        if default is None:
            raise ValueError(f"العنصر {name}: القيمة {key!r} ناقصة")
        return float(default)
    try:
        v = float(d[key])
    except (TypeError, ValueError):
        raise ValueError(f"العنصر {name}: القيمة {key!r} لازم تكون رقم") from None
    if positive and v <= 0:
        raise ValueError(f"العنصر {name}: القيمة {key!r} لازم تكون أكبر من صفر")
    if not positive and v < 0:
        raise ValueError(f"العنصر {name}: القيمة {key!r} ما ينفعش تكون سالبة")
    return v


def _int(d: dict, key: str, name: str, default=None) -> int:
    v = _num(d, key, name, default)
    if v != int(v):
        raise ValueError(f"العنصر {name}: القيمة {key!r} لازم تكون رقم صحيح")
    return int(v)


def _bar(el: str, mark: str, desc: str, dia: float, shape: str, segs: list[float], n: int, count: int,
         settings: Settings, top: bool = False, compression: bool = False) -> BarItem:
    item = BarItem(el, mark, desc, dia, shape, [round(s, 4) for s in segs], n, count)
    lap = settings.rules.lap_length(dia, top=top, compression=compression) / 1000.0
    item.apply_laps(lap, settings.stock_length)
    return item


def _mesh(el: str, prefix: str, desc: str, mesh: dict, len_x: float, len_y: float, cover: float, count: int,
          settings: Settings, top: bool, hooks: bool) -> list[BarItem]:
    """شبكة حديد على مستطيل len_x × len_y. أسياخ x موازية لـ len_x وموزعة على len_y."""
    c = cover / 1000.0
    out = []
    for axis, length, width in (("x", len_x, len_y), ("y", len_y, len_x)):
        dia = _num(mesh, f"dia_{axis}", el)
        s = _num(mesh, f"s_{axis}", el)
        n = count_by_spacing(width - 2 * c, s)
        straight = length - 2 * c
        if straight <= 0:
            raise ValueError(f"العنصر {el}: الغطاء الخرساني أكبر من البعد")
        if hooks:
            h = settings.rules.hook_90(dia) / 1000.0
            segs, shape = [h, straight, h], "جنشين 90°"
        else:
            segs, shape = [straight], "مستقيم"
        out.append(_bar(el, f"{prefix}{axis}", f"{desc} — اتجاه {axis.upper()} (Ø{int(dia)}@{int(s)})",
                        dia, shape, segs, n, count, settings, top=top))
    return out


def _stirrup(el: str, mark: str, dia: float, inner_b: float, inner_h: float, n: int, count: int,
             settings: Settings) -> BarItem:
    hook = settings.rules.stirrup_hook(dia) / 1000.0
    segs = [inner_b, inner_h, inner_b, inner_h, hook, hook]
    item = BarItem(el, mark, f"كانات Ø{int(dia)}", dia, "كانة مقفولة + جنشين 135°",
                   [round(s, 4) for s in segs], n, count)
    item.stock_m = settings.stock_length
    return item


def _extra_bars(el: str, spec: dict, count: int, settings: Settings) -> list[BarItem]:
    out = []
    for i, b in enumerate(spec.get("extra_bars", []) or [], 1):
        segs = b.get("segments")
        if not segs or any(float(s) <= 0 for s in segs):
            raise ValueError(f"العنصر {el}: السيخ الإضافي رقم {i} لازم يكون له أطوال أجزاء موجبة (segments)")
        dia = _num(b, "dia", el)
        out.append(_bar(el, b.get("mark", f"E{i}"), b.get("description", "حديد إضافي"), dia,
                        b.get("shape", "حسب الرسم"), [float(s) for s in segs], _int(b, "n", el), count,
                        settings, top=bool(b.get("top", False))))
    return out


# ------------------------------------------------------------------ العناصر

def calc_footing(spec: dict, settings: Settings) -> ElementResult:
    name = spec.get("name", "قاعدة")
    n = _int(spec, "count", name, 1)
    L, B, H = (_num(spec, k, name) for k in ("L", "B", "H"))
    t_pc = _num(spec, "pc_thickness", name, 0.10, positive=False)
    p_pc = _num(spec, "pc_projection", name, 0.10, positive=False)
    cover = settings.covers["footing"]

    r = ElementResult(name, "footing", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة قواعد", "m³", L * B * H * n),
        Quantity("form", "شدات جوانب القواعد", "m²", 2 * (L + B) * H * n),
    ]
    if t_pc > 0:
        Lp, Bp = L + 2 * p_pc, B + 2 * p_pc
        r.quantities += [
            Quantity("pc", "خرسانة عادية تحت القواعد", "m³", Lp * Bp * t_pc * n),
            Quantity("form_pc", "شدات جوانب الخرسانة العادية", "m²", 2 * (Lp + Bp) * t_pc * n),
        ]
    r.bars += _mesh(name, "B", "شبكة سفلية", spec["bottom"] if "bottom" in spec else {}, L, B, cover, n,
                    settings, top=False, hooks=True)
    if spec.get("top"):
        r.bars += _mesh(name, "T", "شبكة علوية", spec["top"], L, B, cover, n, settings, top=True, hooks=True)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_column(spec: dict, settings: Settings) -> ElementResult:
    name = spec.get("name", "عمود")
    n = _int(spec, "count", name, 1)
    b, t, h = (_num(spec, k, name) for k in ("b", "t", "height"))
    cover = settings.covers["column"] / 1000.0
    bars = spec.get("bars") or {}
    st = spec.get("stirrups") or {}

    r = ElementResult(name, "column", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة أعمدة", "m³", b * t * h * n),
        Quantity("form", "شدات أعمدة", "m²", 2 * (b + t) * h * n),
    ]
    dia = _num(bars, "dia", name)
    nb = _int(bars, "n", name)
    bottom_ext = _num(spec, "bottom_extension", name, 0.0, positive=False)
    if spec.get("top_floor"):
        hook = settings.rules.hook_90(dia) / 1000.0
        segs, shape = [bottom_ext, h - cover, hook], "جنش 90° أعلى"
        segs = [s for s in segs if s > 0]
        top_ext_desc = "آخر دور: جنش في البلاطة"
    else:
        lap = settings.rules.lap_length(dia, compression=True) / 1000.0
        segs = [s for s in (bottom_ext, h, lap) if s > 0]
        shape, top_ext_desc = "مستقيم", f"وصلة الدور اللي فوق {lap:.2f} م"
    item = _bar(name, "C1", f"حديد رأسي {nb}Ø{int(dia)} ({top_ext_desc})", dia, shape, segs, nb, n,
                settings, compression=True)
    r.bars.append(item)

    sdia, ss = _num(st, "dia", name), _num(st, "s", name)
    n_st = count_by_spacing(h, ss)
    r.bars.append(_stirrup(name, "S1", sdia, b - 2 * cover, t - 2 * cover, n_st, n, settings))
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_beam(spec: dict, settings: Settings) -> ElementResult:
    name = spec.get("name", "كمرة")
    n = _int(spec, "count", name, 1)
    b, h, L = (_num(spec, k, name) for k in ("b", "h", "length"))
    ts = _num(spec, "slab_thickness", name, 0.0, positive=False)
    sup = _num(spec, "support_width", name, 0.30)
    cover = settings.covers["beam"] / 1000.0
    if ts >= h:
        raise ValueError(f"العنصر {name}: سمك البلاطة أكبر من أو يساوي عمق الكمرة")
    drop = h - ts

    r = ElementResult(name, "beam", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة كمرات (أسفل البلاطة)", "m³", b * drop * L * n),
        Quantity("form", "شدات كمرات (قاع + جانبين)", "m²", (b + 2 * drop) * L * n),
    ]
    bar_len = L + 2 * (sup - cover)
    for key, mark, desc, top in (("bottom", "B1", "تسليح سفلي", False), ("top", "T1", "تسليح علوي", True)):
        spec_b = spec.get(key)
        if not spec_b:
            continue
        dia, nb = _num(spec_b, "dia", name), _int(spec_b, "n", name)
        hook = settings.rules.hook_90(dia) / 1000.0
        r.bars.append(_bar(name, mark, f"{desc} {nb}Ø{int(dia)}", dia, "جنشين 90° في الركائز",
                           [hook, bar_len, hook], nb, n, settings, top=top))
    st = spec.get("stirrups") or {}
    sdia, ss = _num(st, "dia", name), _num(st, "s", name)
    r.bars.append(_stirrup(name, "S1", sdia, b - 2 * cover, h - 2 * cover, count_by_spacing(L, ss), n, settings))
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_slab(spec: dict, settings: Settings) -> ElementResult:
    name = spec.get("name", "بلاطة")
    n = _int(spec, "count", name, 1)
    lx, ly, t = (_num(spec, k, name) for k in ("lx", "ly", "thickness"))
    cover = settings.covers["slab"]
    hooks = bool(spec.get("end_hooks", True))

    r = ElementResult(name, "slab", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة بلاطات", "m³", lx * ly * t * n),
        Quantity("form", "شدات بلاطات (قاع)", "m²", lx * ly * n),
    ]
    if spec.get("edge_formwork"):
        r.quantities.append(Quantity("form", "شدات حواف البلاطات", "m²", 2 * (lx + ly) * t * n))
    r.bars += _mesh(name, "B", "شبكة سفلية", spec["bottom"] if "bottom" in spec else {}, lx, ly, cover, n,
                    settings, top=False, hooks=hooks)
    if spec.get("top"):
        r.bars += _mesh(name, "T", "شبكة علوية", spec["top"], lx, ly, cover, n, settings, top=True, hooks=hooks)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


CALCULATORS = {
    "footing": calc_footing,
    "column": calc_column,
    "beam": calc_beam,
    "slab": calc_slab,
}


def calculate(spec: dict, settings: Settings) -> ElementResult:
    kind = spec.get("type")
    if kind not in CALCULATORS:
        raise ValueError(f"نوع عنصر غير معروف: {kind!r}. الأنواع المتاحة: {', '.join(CALCULATORS)}")
    return CALCULATORS[kind](spec, settings)
