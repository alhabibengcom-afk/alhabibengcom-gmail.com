"""تحويل Report لـ JSON (بما فيه قيم numpy والقيم غير المحدودة)."""
from __future__ import annotations

import math

from ecp203.params import Ref
from ecp203.report import Report


def plain(v):
    """حوّل أي قيمة لنوع JSON قياسي."""
    if v is None or isinstance(v, (bool, str, int)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [plain(x) for x in v]
    if hasattr(v, "tolist"):  # numpy array / scalar
        return plain(v.tolist())
    return str(v)


def ref_dict(r: Ref | None):
    if r is None:
        return None
    return {"code": r.code, "clause": r.clause, "page": r.page, "verified": r.verified,
            "note": r.note, "text": str(r)}


def report_dict(rep: Report) -> dict:
    return {
        "title": rep.title,
        "ok": bool(rep.ok),
        "inputs": plain(rep.inputs),
        "results": plain(rep.results),
        "checks": [{"desc": c.desc, "demand": plain(c.demand), "capacity": plain(c.capacity), "unit": c.unit,
                    "relation": c.relation, "ok": bool(c.ok), "ref": ref_dict(c.ref)} for c in rep.checks],
        "steps": [{"desc": s.desc, "formula": s.formula, "subst": s.subst, "value": plain(s.value),
                   "unit": s.unit, "ref": ref_dict(s.ref)} for s in rep.steps],
        "notes": list(rep.notes),
        "unverified_refs": [ref_dict(r) for r in rep.unverified_refs()],
        "children": [report_dict(ch) for ch in rep.children],
    }
