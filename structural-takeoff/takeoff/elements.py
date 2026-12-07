"""العناصر الإنشائية وحساب كمياتها: خرسانة، شدات، وأسياخ الحديد.

الأبعاد بالمتر، والقطر والمسافات والغطاء بالمليمتر.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from .codes import BEAM_OFFICE, PT_OFFICE, REF_BEAM_OFFICE, REF_PT_OFFICE, REF_STRAND, STRANDS, CodeRules
from .rebar import BarItem, count_by_spacing

ELEMENT_TYPES = {
    "footing": "قواعد منفصلة",
    "combined_footing": "قواعد مشتركة",
    "strip_footing": "قواعد شريطية",
    "raft": "لبشة",
    "tie_beam": "ميد",
    "column": "أعمدة",
    "wall": "حوائط خرسانية",
    "beam": "كمرات",
    "slab": "بلاطات مصمتة",
    "ribbed_slab": "بلاطات هوردي",
    "pt_slab": "بلاطات بوست تنشن",
    "stair": "سلالم",
}


# الغطاء الخرساني الافتراضي (mm) لكل فئة، وكل نوع عنصر بياخد غطاء فئته
DEFAULT_COVERS = {"footing": 75.0, "tie_beam": 50.0, "column": 40.0, "wall": 30.0, "beam": 30.0, "slab": 25.0}
COVER_GROUP = {
    "footing": "footing", "combined_footing": "footing", "strip_footing": "footing", "raft": "footing",
    "tie_beam": "tie_beam", "column": "column", "wall": "wall", "beam": "beam",
    "slab": "slab", "ribbed_slab": "slab", "pt_slab": "slab", "stair": "slab",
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
    covers: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_COVERS))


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

FOUNDATION_TEXT = {  # (خرسانة مسلحة، شدات، خرسانة عادية)
    "footing": ("خرسانة مسلحة قواعد", "شدات جوانب القواعد", "خرسانة عادية تحت القواعد"),
    "combined_footing": ("خرسانة مسلحة قواعد مشتركة", "شدات جوانب القواعد", "خرسانة عادية تحت القواعد"),
    "raft": ("خرسانة مسلحة لبشة", "شدات جوانب اللبشة", "خرسانة عادية تحت اللبشة"),
}


def _blinding(r: ElementResult, L: float, B: float, spec: dict, name: str, n: int, desc: str) -> None:
    """الخرسانة العادية تحت عنصر مستطيل (بالبروز) وشدات جوانبها."""
    t_pc = _num(spec, "pc_thickness", name, 0.10, positive=False)
    p_pc = _num(spec, "pc_projection", name, 0.10, positive=False)
    if t_pc > 0:
        Lp, Bp = L + 2 * p_pc, B + 2 * p_pc
        r.quantities += [
            Quantity("pc", desc, "m³", Lp * Bp * t_pc * n),
            Quantity("form_pc", "شدات جوانب الخرسانة العادية", "m²", 2 * (Lp + Bp) * t_pc * n),
        ]


def calc_footing(spec: dict, settings: Settings, kind: str = "footing") -> ElementResult:
    """القاعدة المنفصلة والمشتركة واللبشة: مستطيل L×B×H بشبكة سفلية وعلوية اختيارية."""
    name = spec.get("name", "قاعدة")
    n = _int(spec, "count", name, 1)
    L, B, H = (_num(spec, k, name) for k in ("L", "B", "H"))
    cover = settings.covers[COVER_GROUP[kind]]
    rc_txt, form_txt, pc_txt = FOUNDATION_TEXT[kind]

    r = ElementResult(name, kind, n)
    r.quantities += [
        Quantity("rc", rc_txt, "m³", L * B * H * n),
        Quantity("form", form_txt, "m²", 2 * (L + B) * H * n),
    ]
    _blinding(r, L, B, spec, name, n, pc_txt)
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
    cover = settings.covers[COVER_GROUP["column"]] / 1000.0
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
    cover = settings.covers[COVER_GROUP["beam"]] / 1000.0
    if ts >= h:
        raise ValueError(f"العنصر {name}: سمك البلاطة أكبر من أو يساوي عمق الكمرة")
    drop = h - ts

    r = ElementResult(name, "beam", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة كمرات (أسفل البلاطة)", "m³", b * drop * L * n),
        Quantity("form", "شدات كمرات (قاع + جانبين)", "m²", (b + 2 * drop) * L * n),
    ]
    if spec.get("spans"):
        _beam_bars_office(r, spec, name, n, settings, b, h, sup, cover)
    else:
        _beam_bars(r, spec, name, n, settings, L, b, h, sup, cover)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_slab(spec: dict, settings: Settings) -> ElementResult:
    name = spec.get("name", "بلاطة")
    n = _int(spec, "count", name, 1)
    t = _num(spec, "thickness", name)
    lx, ly, area, perim = _slab_outline(spec, name)
    cover = settings.covers[COVER_GROUP["slab"]]
    hooks = bool(spec.get("end_hooks", True))

    r = ElementResult(name, "slab", n)
    drop_vol, drop_side = _drops(spec, name, t)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة بلاطات", "m³", (area * t + drop_vol) * n),
        Quantity("form", "شدات بلاطات (قاع)", "m²", (area - _soffit_deduct(spec, name, area)) * n),
    ]
    if spec.get("edge_formwork"):
        r.quantities.append(Quantity("form", "شدات حواف البلاطات", "m²", perim * t * n))
    if drop_side:
        r.quantities.append(Quantity("form", "شدات جوانب الدروب", "m²", drop_side * n))
    if (spec.get("bottom") or spec.get("top")) and not (lx and ly):
        raise ValueError(f"العنصر {name}: الشبكة محتاجة lx و ly")
    if lx and ly:
        r.bars += _mesh(name, "B", "شبكة سفلية", spec["bottom"] if "bottom" in spec else {}, lx, ly, cover, n,
                        settings, top=False, hooks=hooks)
    if spec.get("top"):
        r.bars += _mesh(name, "T", "شبكة علوية", spec["top"], lx, ly, cover, n, settings, top=True, hooks=hooks)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def _beam_bars(r: ElementResult, spec: dict, name: str, n: int, settings: Settings, length: float, b: float,
               h: float, sup: float, cover: float) -> None:
    """حديد سفلي وعلوي بجنش في الركائز، وكانات — للكمرات والميد."""
    bar_len = length + 2 * (sup - cover)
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
    r.bars.append(_stirrup(name, "S1", sdia, b - 2 * cover, h - 2 * cover, count_by_spacing(length, ss), n,
                           settings))


def _beam_bars_office(r: ElementResult, spec: dict, name: str, n: int, settings: Settings, b: float, h: float,
                      sup: float, cover: float) -> None:
    """كمرة مستمرة على بحور (من جدول الكمرات): علوي عند كل ركيزة، سفلي مستمر، skin، وكانات بمنطقتين."""
    spans = [float(x) for x in spec["spans"]]
    if not spans or any(x <= 0 for x in spans):
        raise ValueError(f"العنصر {name}: البحور (spans) لازم تكون أطوال موجبة")
    k = BEAM_OFFICE
    settings.rules.used[str(REF_BEAM_OFFICE)] = REF_BEAM_OFFICE
    total, bend = sum(spans), k["bottom_bend"]
    bot = spec.get("bottom") or {}
    if bot:
        dia, nb = _num(bot, "dia", name), _int(bot, "n", name)
        r.bars.append(_bar(name, "B1", f"تسليح سفلي مستمر {nb}Ø{int(dia)}", dia, "مستمر + ثنية الطرفين",
                           [bend, total, bend], nb, n, settings))
    top = spec.get("top") or {}
    if top:
        dia, nt = _num(top, "dia", name), _int(top, "n", name)
        lens: dict[float, int] = {}
        for i in range(len(spans) + 1):
            left = spans[i - 1] if i > 0 else 0.0
            right = spans[i] if i < len(spans) else 0.0
            end = i in (0, len(spans))
            L = k["top_extent"] * (left + right) + (k["end_anchor"] if end else sup)
            lens[round(L, 3)] = lens.get(round(L, 3), 0) + nt
        for j, (L, cnt) in enumerate(sorted(lens.items()), 1):
            r.bars.append(_bar(name, f"T{j}", f"تسليح علوي عند الركائز Ø{int(dia)}", dia, "مستقيم", [L], cnt, n,
                               settings, top=True))
    skin = spec.get("skin") or {}
    if skin:
        dia, ns = _num(skin, "dia", name), _int(skin, "n", name)
        r.bars.append(_bar(name, "SK", f"حديد جانبي (skin) {ns}Ø{int(dia)}", dia, "مستقيم", [total + 2 * bend],
                           ns, n, settings))
    st = spec.get("stirrups") or {}
    sdia, s_end = _num(st, "dia", name), _num(st, "s", name)
    cnt = sum(2 * math.ceil(k["stirrup_end_zone"] * x / (s_end / 1000.0) - 1e-9)
              + math.ceil((1 - 2 * k["stirrup_end_zone"]) * x / (k["stirrup_mid"] / 1000.0) - 1e-9) for x in spans)
    r.bars.append(_stirrup(name, "S1", sdia, b - 2 * cover, h - 2 * cover, cnt, n, settings))


def calc_tie_beam(spec: dict, settings: Settings) -> ElementResult:
    """الميدة: على الأرض فوق خرسانة عادية، شدات الجانبين بس."""
    name = spec.get("name", "ميدة")
    n = _int(spec, "count", name, 1)
    b, h, L = (_num(spec, k, name) for k in ("b", "h", "length"))
    sup = _num(spec, "support_width", name, 0.50)
    cover = settings.covers[COVER_GROUP["tie_beam"]] / 1000.0
    r = ElementResult(name, "tie_beam", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة ميد", "m³", b * h * L * n),
        Quantity("form", "شدات ميد (جانبين)", "m²", 2 * h * L * n),
    ]
    _blinding(r, L, b, spec, name, n, "خرسانة عادية تحت الميد")
    # البروز في الطول مش موجود (الميدة بين القواعد): نشيل الزيادة في الطول من الخرسانة العادية
    p_pc = _num(spec, "pc_projection", name, 0.10, positive=False)
    t_pc = _num(spec, "pc_thickness", name, 0.10, positive=False)
    for q in r.quantities:
        if q.key == "pc":
            q.value = (b + 2 * p_pc) * L * t_pc * n
        elif q.key == "form_pc":
            q.value = 2 * L * t_pc * n
    if spec.get("spans"):
        _beam_bars_office(r, spec, name, n, settings, b, h, sup, cover)
    else:
        _beam_bars(r, spec, name, n, settings, L, b, h, sup, cover)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_strip_footing(spec: dict, settings: Settings) -> ElementResult:
    """القاعدة الشريطية تحت حائط: حديد رئيسي عرضي + حديد توزيع طولي."""
    name = spec.get("name", "قاعدة شريطية")
    n = _int(spec, "count", name, 1)
    L, B, H = (_num(spec, k, name) for k in ("length", "B", "H"))
    cover = settings.covers[COVER_GROUP["strip_footing"]] / 1000.0
    r = ElementResult(name, "strip_footing", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة قواعد شريطية", "m³", L * B * H * n),
        Quantity("form", "شدات جوانب القواعد", "m²", 2 * (L + B) * H * n),
    ]
    _blinding(r, L, B, spec, name, n, "خرسانة عادية تحت القواعد")
    main, dist = spec.get("main") or {}, spec.get("dist") or {}
    dia, s = _num(main, "dia", name), _num(main, "s", name)
    hook = settings.rules.hook_90(dia) / 1000.0
    r.bars.append(_bar(name, "M1", f"حديد رئيسي عرضي Ø{int(dia)}@{int(s)}", dia, "جنشين 90°",
                       [hook, B - 2 * cover, hook], count_by_spacing(L - 2 * cover, s), n, settings))
    ddia, ds = _num(dist, "dia", name), _num(dist, "s", name)
    r.bars.append(_bar(name, "D1", f"حديد توزيع طولي Ø{int(ddia)}@{int(ds)}", ddia, "مستقيم",
                       [L - 2 * cover], count_by_spacing(B - 2 * cover, ds), n, settings))
    if spec.get("top"):
        r.bars += _mesh(name, "T", "شبكة علوية", spec["top"], L, B, cover * 1000, n, settings, top=True, hooks=True)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_wall(spec: dict, settings: Settings) -> ElementResult:
    """حائط خرساني (قص أو ساند): حديد رأسي وأفقي على وش أو وشين."""
    name = spec.get("name", "حائط")
    n = _int(spec, "count", name, 1)
    L, t, h = (_num(spec, k, name) for k in ("length", "thickness", "height"))
    faces = _int(spec, "faces", name, 2)
    if faces not in (1, 2):
        raise ValueError(f"العنصر {name}: عدد أوجه التسليح لازم يكون 1 أو 2")
    cover = settings.covers[COVER_GROUP["wall"]] / 1000.0
    r = ElementResult(name, "wall", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة حوائط", "m³", L * t * h * n),
        Quantity("form", "شدات حوائط (وشين + أطراف)", "m²", (2 * L + 2 * t) * h * n),
    ]
    v, hz = spec.get("vertical") or {}, spec.get("horizontal") or {}
    vdia, vs = _num(v, "dia", name), _num(v, "s", name)
    bottom_ext = _num(spec, "bottom_extension", name, 0.0, positive=False)
    if spec.get("top_floor"):
        segs = [bottom_ext, h - cover, settings.rules.hook_90(vdia) / 1000.0]
        top_txt = "جنش أعلى"
    else:
        lap = settings.rules.lap_length(vdia) / 1000.0
        segs = [bottom_ext, h, lap]
        top_txt = f"وصلة {lap:.2f} م للي فوق"
    nv = count_by_spacing(L - 2 * cover, vs) * faces
    r.bars.append(_bar(name, "V1", f"حديد رأسي Ø{int(vdia)}@{int(vs)} × {faces} وش ({top_txt})", vdia, "مستقيم",
                       [x for x in segs if x > 0], nv, n, settings))
    hdia, hs = _num(hz, "dia", name), _num(hz, "s", name)
    hook = settings.rules.hook_90(hdia) / 1000.0
    nh = count_by_spacing(h - 2 * cover, hs) * faces
    r.bars.append(_bar(name, "H1", f"حديد أفقي Ø{int(hdia)}@{int(hs)} × {faces} وش", hdia, "جنشين 90° في الأطراف",
                       [hook, L - 2 * cover, hook], nh, n, settings))
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_stair(spec: dict, settings: Settings) -> ElementResult:
    """قلبة سلم: بلاطة مايلة + الدرج. الصدفة (البسطة) بتتحسب كبلاطة لوحدها."""
    name = spec.get("name", "سلم")
    n = _int(spec, "count", name, 1)
    going, rise, w, waist = (_num(spec, k, name) for k in ("going", "rise", "width", "waist"))
    steps = _int(spec, "steps", name)
    cover = settings.covers[COVER_GROUP["stair"]] / 1000.0
    incl = math.hypot(going, rise)
    riser, tread = rise / steps, going / steps
    steps_area = steps * riser * tread / 2          # مساحة مثلثات الدرج في القطاع
    r = ElementResult(name, "stair", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة سلالم", "m³", (waist * incl + steps_area) * w * n),
        Quantity("form", "شدات سلالم (بطنية + قوائم + جوانب)", "m²",
                 (incl * w + steps * riser * w + 2 * (waist * incl + steps_area)) * n),
    ]
    main, dist = spec.get("main") or {}, spec.get("dist") or {}
    dia, s = _num(main, "dia", name), _num(main, "s", name)
    ld = settings.rules.development_length(dia) / 1000.0
    r.bars.append(_bar(name, "M1", f"حديد رئيسي Ø{int(dia)}@{int(s)} (+ Ld {ld:.2f} م في كل طرف)", dia, "مستقيم",
                       [ld, incl, ld], count_by_spacing(w - 2 * cover, s), n, settings))
    ddia, ds = _num(dist, "dia", name), _num(dist, "s", name)
    r.bars.append(_bar(name, "D1", f"حديد توزيع Ø{int(ddia)}@{int(ds)}", ddia, "مستقيم", [w - 2 * cover],
                       count_by_spacing(incl, ds), n, settings))
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def calc_ribbed_slab(spec: dict, settings: Settings) -> ElementResult:
    """هوردي اتجاه واحد (أعصاب موازية لـ X) أو اتجاهين."""
    name = spec.get("name", "هوردي")
    n = _int(spec, "count", name, 1)
    lx, ly, t, ts, br, s = (_num(spec, k, name) for k in ("lx", "ly", "thickness", "topping", "rib_width",
                                                           "rib_spacing"))
    bl, bw = _num(spec, "block_length", name, 0.40), _num(spec, "block_width", name, 0.20)
    if ts >= t:
        raise ValueError(f"العنصر {name}: سمك البلاطة العلوية لازم يكون أقل من السمك الكلي")
    if br >= s:
        raise ValueError(f"العنصر {name}: عرض العصب لازم يكون أقل من المسافة بين الأعصاب")
    two_way = bool(spec.get("two_way", False))
    hr = t - ts
    nx = max(1, round(ly / s))                       # أعصاب موازية لـ X موزعة على ly
    ny = max(1, round(lx / s)) if two_way else 0
    ribs_plan = nx * br * lx + ny * br * ly - nx * ny * br * br
    cover = settings.covers[COVER_GROUP["ribbed_slab"]]
    r = ElementResult(name, "ribbed_slab", n)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة بلاطات هوردي", "m³", (lx * ly * ts + ribs_plan * hr) * n),
        Quantity("form", "شدات بلاطات (قاع)", "m²", lx * ly * n),
        Quantity("blocks", f"بلوكات هوردي {bl * 100:.0f}×{bw * 100:.0f}×{hr * 100:.0f} سم", "No.",
                 math.ceil((lx * ly - ribs_plan) / (bl * bw) - 1e-9) * n),
    ]
    rib = spec.get("rib") or {}
    dia, nb = _num(rib, "dia", name), _int(rib, "n", name)
    c = cover / 1000.0
    hook = settings.rules.hook_90(dia) / 1000.0
    for axis, n_ribs, length in (("X", nx, lx), ("Y", ny, ly)):
        if n_ribs:
            r.bars.append(_bar(name, f"R{axis}", f"حديد أعصاب اتجاه {axis}: {n_ribs} عصب × {nb}Ø{int(dia)}", dia,
                               "جنشين 90°", [hook, length - 2 * c, hook], n_ribs * nb, n, settings))
    if spec.get("mesh"):
        r.bars += _mesh(name, "M", "شبكة البلاطة العلوية", spec["mesh"], lx, ly, cover, n, settings, top=True,
                        hooks=False)
    r.bars += _extra_bars(name, spec, n, settings)
    return r


def _slab_outline(spec: dict, name: str) -> tuple[float, float, float, float]:
    """أبعاد البلاطة: lx و ly، أو مساحة ومحيط لبلاطة غير منتظمة (من رسمة مثلاً)."""
    if spec.get("area"):
        area = _num(spec, "area", name)
        perim = _num(spec, "perimeter", name)
        lx = float(spec.get("lx") or 0)
        ly = float(spec.get("ly") or 0)
        return lx, ly, area, perim
    lx, ly = _num(spec, "lx", name), _num(spec, "ly", name)
    return lx, ly, lx * ly, 2 * (lx + ly)


def _soffit_deduct(spec: dict, name: str, area: float) -> float:
    """مساحة تتخصم من شدة القاع (قاع الكمرات اللي تحت البلاطة محسوب في شداتها)."""
    d = _num(spec, "soffit_deduct", name, 0.0, positive=False)
    if d < 0 or d >= area:
        raise ValueError(f"العنصر {name}: الخصم من شدة القاع لازم يكون أقل من مساحة البلاطة")
    return d


def _drops(spec: dict, name: str, t: float) -> tuple[float, float]:
    """الدروب بانل: الخرسانة الزيادة تحت البلاطة وشدات جوانبها (القاع محسوب مع البلاطة)."""
    vol = side = 0.0
    for i, d in enumerate(spec.get("drops") or [], 1):
        dn = f"{name} دروب {i}"
        dt = _num(d, "thickness", dn)
        if d.get("area"):
            d_area, d_perim = _num(d, "area", dn), _num(d, "perimeter", dn)
        else:
            dl, db = _num(d, "lx", dn), _num(d, "ly", dn)
            d_area, d_perim = dl * db, 2 * (dl + db)
        extra = dt - t
        if extra <= 0:
            raise ValueError(f"العنصر {name}: سمك الدروب {i} لازم يكون أكبر من سمك البلاطة")
        k = _int(d, "count", name, 1)
        vol += k * d_area * extra
        side += k * d_perim * extra
    return vol, side


def _pt_tendon_list(spec: dict, name: str, n: int, system: str, strand: str, mass: float, allowance: float,
                    chair_sp: float, sys_txt: str, settings: Settings) -> list[Quantity]:
    """كابلات بأطوالها (من الرسمة): {id, length, strands, live_ends}. المراسي والدكت متقسمين بعدد الأسلاك."""
    strand_len = chairs = 0.0
    live: Counter = Counter()
    dead: Counter = Counter()
    duct: Counter = Counter()
    couplers = wedges = 0
    grout = 0.0
    for i, td in enumerate(spec["tendons"], 1):
        tid = td.get("id") or str(i)
        length, ns = _num(td, "length", f"{name} {tid}"), _int(td, "strands", f"{name} {tid}")
        le = _int(td, "live_ends", f"{name} {tid}", 1)
        if le not in (1, 2):
            raise ValueError(f"العنصر {name}: الكابل {tid}: الأطراف الحية 1 أو 2")
        strand_len += ns * (length + le * allowance)
        chairs += math.ceil(length / chair_sp - 1e-9) + 1      # قاعدة المكتب: تقريب لأعلى + 1
        if system == "unbonded":                 # مرساة لكل سلك
            live[1] += ns * le
            dead[1] += ns * (2 - le)
            wedges += ns * le
        else:
            live[ns] += le
            dead[ns] += 2 - le
            duct[ns] += length
            wedges += ns * 2
            couplers += max(math.ceil(length / PT_OFFICE["duct_piece"] - 1e-9) - 1, 0)
            grout += length * PT_OFFICE["grout_rate"][4 if ns <= 4 else 5]
    if spec.get("chairs") is not None:
        chairs = _int(spec, "chairs", name, 0)

    q = [Quantity("strand", f"كابلات شد لاحق Ø{strand} مم ({sys_txt})", "ton", strand_len * mass * n / 1000.0)]
    for key, counter, txt in (("anchor_live", live, "مراسي شد حية"), ("anchor_dead", dead, "مراسي ميتة")):
        for ns in sorted(counter):
            if counter[ns]:
                size = "" if system == "unbonded" else f" {ns} أسلاك"
                q.append(Quantity(key, f"{txt}{size} ({sys_txt})", "No.", counter[ns] * n))
    q.append(Quantity("wedges", "خوابير (Wedges)", "No.", wedges * n))
    q.append(Quantity("pockets", "قوالب جيوب الأطراف الحية (Pocket formers)", "No.", sum(live.values()) * n))
    q.append(Quantity("chairs", "كراسي كابلات", "No.", chairs * n))
    for ns in sorted(duct):
        q.append(Quantity("duct", f"دكت لكابلات {ns} أسلاك", "m", duct[ns] * n))
    if system == "bonded":
        settings.rules.used[str(REF_PT_OFFICE)] = REF_PT_OFFICE
        q.append(Quantity("couplers", "وصلات دكت", "No.", couplers * n))
        q.append(Quantity("grout", "جراوت حقن الدكت", "m³", grout * n))
    return q


def calc_pt_slab(spec: dict, settings: Settings) -> ElementResult:
    """بلاطة بوست تنشن: خرسانة، شدات، كابلات، مراسي، دكت، كراسي، وحديد عادي."""
    name = spec.get("name", "بلاطة بوست تنشن")
    n = _int(spec, "count", name, 1)
    t = _num(spec, "thickness", name)
    lx, ly, area, perim = _slab_outline(spec, name)
    system = spec.get("system", "unbonded")
    if system not in ("unbonded", "bonded"):
        raise ValueError(f"العنصر {name}: نظام الشد لازم يكون unbonded أو bonded")
    strand = str(spec.get("strand", "12.7"))
    if strand not in STRANDS:
        raise ValueError(f"العنصر {name}: قطر الكابل لازم يكون {' أو '.join(STRANDS)}")
    settings.rules.used[str(REF_STRAND)] = REF_STRAND
    mass = STRANDS[strand]["mass"]
    allowance = _num(spec, "stressing_allowance", name, 0.50, positive=False)
    chair_sp = _num(spec, "chair_spacing", name, 1.0)
    double = bool(spec.get("double_end", False))
    live_ends = 2 if double else 1

    r = ElementResult(name, "pt_slab", n)
    drop_vol, drop_side = _drops(spec, name, t)
    r.quantities += [
        Quantity("rc", "خرسانة مسلحة بلاطات بوست تنشن", "m³", (area * t + drop_vol) * n),
        Quantity("form", "شدات بلاطات (قاع)", "m²", (area - _soffit_deduct(spec, name, area)) * n),
    ]
    if spec.get("edge_formwork", True):
        r.quantities.append(Quantity("form", "شدات حواف البلاطات", "m²", perim * t * n))
    if drop_side:
        r.quantities.append(Quantity("form", "شدات جوانب الدروب", "m²", drop_side * n))

    sys_txt = "غير مترابط" if system == "unbonded" else "مترابط"
    tendon_list = spec.get("tendons")
    if tendon_list:
        r.quantities += _pt_tendon_list(spec, name, n, system, strand, mass, allowance, chair_sp, sys_txt, settings)
    else:
        strand_len = live = dead = duct = chairs = 0.0
        tendons_total = 0
        for key, length in (("tendons_x", lx), ("tendons_y", ly)):
            td = spec.get(key) or {}
            nt = _int(td, "n", name, 0) if td.get("n") else 0
            if not nt:
                continue
            if not length:
                raise ValueError(f"العنصر {name}: لازم lx و ly لحساب الكابلات بالعدد")
            ns = _int(td, "strands", name)
            tendons_total += nt
            strand_len += nt * ns * (length + live_ends * allowance)
            units = nt * ns if system == "unbonded" else nt      # مرساة لكل كابل مفرد أو لكل مجموعة
            live += units * live_ends
            dead += units * (2 - live_ends)
            if system == "bonded":
                duct += nt * length
            chairs += nt * (math.floor(length / chair_sp + 1e-9) + 1)
        if not tendons_total:
            raise ValueError(f"العنصر {name}: لازم يكون فيه كابلات في اتجاه واحد على الأقل")
        if spec.get("chairs") is not None:
            chairs = _int(spec, "chairs", name, 0)
        r.quantities += [
            Quantity("strand", f"كابلات شد لاحق Ø{strand} مم ({sys_txt})", "ton", strand_len * mass * n / 1000.0),
            Quantity("anchor_live", f"مراسي شد حية ({sys_txt})", "No.", live * n),
            Quantity("anchor_dead", f"مراسي ميتة ({sys_txt})", "No.", dead * n),
            Quantity("chairs", "كراسي كابلات", "No.", chairs * n),
        ]
        if duct:
            r.quantities.append(Quantity("duct", "دكت (Duct) للكابلات المترابطة", "m", duct * n))

    if (spec.get("bottom") or spec.get("top")) and not (lx and ly):
        raise ValueError(f"العنصر {name}: الشبكة محتاجة lx و ly")
    cover = settings.covers[COVER_GROUP["pt_slab"]]
    for key, prefix, desc, top in (("bottom", "B", "شبكة سفلية", False), ("top", "T", "شبكة علوية", True)):
        if spec.get(key):
            r.bars += _mesh(name, prefix, desc, spec[key], lx, ly, cover, n, settings, top=top, hooks=True)
    az = spec.get("anchor_zone")
    if az:
        dia, per = _num(az, "dia", name), _int(az, "n", name)
        length = _num(az, "length", name)
        r.bars.append(_bar(name, "AZ", f"حديد منطقة المراسي {per}Ø{int(dia)} لكل مرساة", dia, "حسب التفصيلة",
                           [length], int((live + dead) * per), n, settings))
    r.bars += _extra_bars(name, spec, n, settings)
    return r


CALCULATORS = {
    "footing": calc_footing,
    "combined_footing": lambda spec, st: calc_footing(spec, st, "combined_footing"),
    "raft": lambda spec, st: calc_footing(spec, st, "raft"),
    "strip_footing": calc_strip_footing,
    "tie_beam": calc_tie_beam,
    "wall": calc_wall,
    "stair": calc_stair,
    "ribbed_slab": calc_ribbed_slab,
    "pt_slab": calc_pt_slab,
    "column": calc_column,
    "beam": calc_beam,
    "slab": calc_slab,
}


def calculate(spec: dict, settings: Settings) -> ElementResult:
    kind = spec.get("type")
    if kind not in CALCULATORS:
        raise ValueError(f"نوع عنصر غير معروف: {kind!r}. الأنواع المتاحة: {', '.join(CALCULATORS)}")
    return CALCULATORS[kind](spec, settings)
