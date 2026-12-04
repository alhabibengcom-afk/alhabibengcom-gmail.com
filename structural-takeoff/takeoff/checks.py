"""مراجعة تفاصيل التسليح على الكود (ECP 203-2020 أو ACI 318-19).

كل شرط بيرجع بالمطلوب والموجود ومرجعه. القيم نفسها في `codes.py` بس.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .codes import (DETAIL_ACI, DETAIL_ECP, REF_DET_ACI_COVER, REF_DET_ACI_RHO, REF_DET_ACI_S, REF_DET_ACI_S_PT,
                    REF_DET_ECP_COVER, REF_DET_ECP_DIA, REF_DET_ECP_RHO, REF_DET_ECP_S, REF_DET_ECP_SD, CodeRules, Ref,
                    REF_ACI_LAP_T, REF_ECP_LAP_T, REF_OVERRIDE, TOP_BAR_DEPTH)


@dataclass
class Check:
    item: str
    required: str
    provided: str
    ok: bool
    ref: Ref
    en: str = ""          # اسم الشرط بالإنجليزي للوحة (DXF)

    @property
    def status(self) -> str:
        if not self.ok:
            return "مرفوض"
        return "مقبول" if self.ref.verified else "مقبول (المرجع محتاج مراجعة)"


EN = {"أقل تسليح (لكل اتجاه)": "MIN STEEL (EACH WAY)", "أصغر قطر": "MIN BAR DIA",
      "أقصى مسافة (رئيسي)": "MAX SPACING (MAIN)", "أقصى مسافة (توزيع)": "MAX SPACING (DIST.)",
      "أقصى مسافة": "MAX SPACING", "أقصى مسافة (علوي فوق الأعمدة)": "MAX SPACING (TOP AT COLUMNS)",
      "أقل غطاء": "MIN COVER", "طول الوصلة (سفلي)": "LAP (BOTTOM)", "طول الوصلة (علوي)": "LAP (TOP)"}


def _c(item, req, prov, ok, ref) -> Check:
    return Check(item, req, prov, bool(ok), ref, EN.get(item, item))


def dxf_lines(checks: list[Check], code_name: str) -> list[str]:
    out = [f"DETAILING CHECK - {code_name}"]
    for c in checks:
        mm = lambda t: t.replace("مم²/م", "mm2/m").replace("مم", "mm")
        flag = "OK" if c.ok else "NOT OK"
        if c.ok and not c.ref.verified:
            flag += " (REF TO BE VERIFIED)"
        out.append(f"  {c.en}: REQ {mm(c.required)} / PROVIDED {mm(c.provided)} - {flag}")
    return out


def check_slab_mesh(rules: CodeRules, thickness_m: float | None, dia: float, spacing: float, cover: float,
                    lap_m: float, pt: bool = False, layers: str = "BT") -> list[Check]:
    """شبكة بلاطة: نفس القطر والمسافة في الاتجاهين. pt=True: بلاطة بوست تنشن (الحديد المترابط فوق الأعمدة)."""
    out: list[Check] = []
    as_prov = math.pi * dia ** 2 / 4 * 1000 / spacing          # مم²/م لكل اتجاه في الطبقة
    h = thickness_m * 1000 if thickness_m else None
    if rules.code == "ECP":
        d = DETAIL_ECP
        if h and not pt:
            req = d["rho_min"] * 1000 * h
            out.append(_c("أقل تسليح (لكل اتجاه)", f"{req:.0f} مم²/م", f"{as_prov:.0f} مم²/م", as_prov >= req,
                          REF_DET_ECP_RHO))
        out.append(_c("أصغر قطر", f"{d['dia_min']:g} مم", f"{dia:g} مم", dia >= d["dia_min"], REF_DET_ECP_DIA))
        out.append(_c("أقصى مسافة (رئيسي)", f"{d['s_max_main']:g} مم", f"{spacing:g} مم",
                      spacing <= d["s_max_main"], REF_DET_ECP_S))
        out.append(_c("أقصى مسافة (توزيع)", f"{d['s_max_dist']:g} مم", f"{spacing:g} مم",
                      spacing <= d["s_max_dist"], REF_DET_ECP_SD))
        out.append(_c("أقل غطاء", f"{d['cover_min']:g} مم", f"{cover:g} مم", cover >= d["cover_min"],
                      REF_DET_ECP_COVER))
    else:
        d = DETAIL_ACI
        if h and not pt:
            req = d["rho_min"] * 1000 * h
            out.append(_c("أقل تسليح (لكل اتجاه)", f"{req:.0f} مم²/م", f"{as_prov:.0f} مم²/م", as_prov >= req,
                          REF_DET_ACI_RHO))
        if pt:
            if "T" in layers:
                s = d["s_max_pt_top"]
                out.append(_c("أقصى مسافة (علوي فوق الأعمدة)", f"{s:g} مم", f"{spacing:g} مم", spacing <= s,
                              REF_DET_ACI_S_PT))
        elif h:
            s = min(d["s_max_h"] * h, d["s_max_abs"])
            out.append(_c("أقصى مسافة", f"{s:g} مم", f"{spacing:g} مم", spacing <= s, REF_DET_ACI_S))
        out.append(_c("أقل غطاء", f"{d['cover_min']:g} مم", f"{cover:g} مم", cover >= d["cover_min"],
                      REF_DET_ACI_COVER))
    # عامل الأسياخ العلوية (ψt / η) بيتطبق بس لو تحت السيخ أكتر من 300 مم خرسانة طازة
    deep = bool(h and h - cover > TOP_BAR_DEPTH)
    for lyr in sorted(set(layers)):
        top = lyr == "T" and deep
        req = rules.lap_length(dia, top=top)
        lap_ref = REF_OVERRIDE if rules.lap_override else (REF_ECP_LAP_T if rules.code == "ECP" else REF_ACI_LAP_T)
        out.append(_c(f"طول الوصلة ({'علوي' if lyr == 'T' else 'سفلي'})", f"{req:.0f} مم", f"{lap_m * 1000:.0f} مم",
                      lap_m * 1000 >= req - 0.5, lap_ref))
    return out
