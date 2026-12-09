"""جداول حصر المكتب المعماري (Revit schedules متصدرة لإكسل).

كل شيت: العنوان في الصف 1، والهيدر في الصف 2 (والصف 3 للأبعاد Length/Height أو Width/Height)،
والقيم نص بالوحدة ("12.5 m²")، ومجموع "Grand total" في الآخر.
البرنامج بيقرا القيم، ويجمعها لكل بند ودور، ويراجع الشيتات (مجموع، شيت منسوخ لدور تاني، ...).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import openpyxl

# البند: (المفتاح، الاسم، الوحدة)؛ الترتيب مهم (الأدق الأول)
KINDS = [
    ("plaster_ceiling_ext", "محارة أسقف خارجية", "m²", ("محار", "اسقف", "خارج")),
    ("plaster_wall_ext", "محارة حوائط خارجية", "m²", ("محار", "خارج")),
    ("plaster_ceiling", "محارة أسقف داخلية", "m²", ("محار", "اسقف")),
    ("plaster_wall", "محارة حوائط داخلية", "m²", ("محار",)),
    ("paint_ceiling", "دهان أسقف داخلية", "m²", ("دهان", "اسقف")),
    ("paint_wall", "دهان حوائط داخلية", "m²", ("دهان",)),
    ("walls", "حوائط (مباني)", "m²", ("حوائط",)),
    ("floors", "أرضيات", "m²", ("ارضيات",)),
    ("skirting", "وزر", "m", ("وزر",)),
    ("doors", "أبواب", "m²", ("ابواب",)),
    ("windows", "شبابيك", "m²", ("شبابيك",)),
]
KIND_NAME = {k: (n, u) for k, n, u, _ in KINDS}

FLOOR_WORDS = [("بدروم", "B"), ("ارض", "GF"), ("الاول", "1F"), ("الثان", "2F"), ("الثالث", "3F"),
               ("الرابع", "4F"), ("الخامس", "5F"), ("السادس", "6F"), ("السابع", "7F"), ("الثامن", "8F")]
FLOOR_ORDER = ["B2", "B1", "B", "GF"] + [f"{i}F" for i in range(1, 30)] + ["RF", "Roof", "؟"]
LEVEL_RE = re.compile(r"^\s*\d{2,3}\s*-\s*(\S+)")
NUM_RE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)")


def _norm(s: str) -> str:
    return s.replace("أ", "ا").replace("إ", "ا").replace("ى", "ي").replace("ه ", "ة ")


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    m = NUM_RE.match(str(v)) if v not in (None, "") else None
    return float(m.group(1)) if m else None


def kind_of(title: str) -> str | None:
    t = _norm(title)
    for k, _, _, words in KINDS:
        if all(w in t for w in words):
            return k
    return None


def floor_of_title(title: str) -> str | None:
    t = _norm(title).replace("ارضيات", "")
    for w, code in FLOOR_WORDS:
        if w in t:
            return code
    return None


def floor_of_level(level: str) -> str:
    m = LEVEL_RE.match(str(level))
    code = m.group(1) if m else str(level).strip()
    return "B" if code.lower().startswith("bas") else code


@dataclass
class Row:
    floor: str
    type: str
    count: float
    qty: float              # المساحة م² (أو الطول م للوزر)
    volume: float | None = None
    width: float | None = None
    height: float | None = None


@dataclass
class Sheet:
    name: str
    title: str
    kind: str | None
    floor: str | None
    rows: list[Row] = field(default_factory=list)
    grand_total: float | None = None
    signature: str = ""

    @property
    def total(self) -> float:
        return sum(r.qty for r in self.rows)


def _columns(r2, r3) -> dict[str, int]:
    cols: dict[str, int] = {}
    for i in range(max(len(r2), len(r3))):
        for h in (r3[i] if i < len(r3) else None, r2[i] if i < len(r2) else None):
            h = str(h or "").strip().lower()
            if not h:
                continue
            key = {"dimantions": None, "dimensions": None, "base constraint": "level", "type mark": "mark",
                   "width": "length"}.get(h, h)
            if key and key not in cols:
                cols[key] = i
            break
    return cols


def read_sheet(ws) -> Sheet:
    rows = list(ws.iter_rows(values_only=True))
    title = str(rows[0][0] or ws.title).strip() if rows else ws.title
    sh = Sheet(ws.title, title, kind_of(title) or kind_of(ws.title), floor_of_title(title))
    if len(rows) < 3:
        return sh
    cols = _columns(rows[1], rows[2])
    qcol = cols.get("area", cols.get("length")) if sh.kind != "skirting" else cols.get("length")
    if qcol is None:
        return sh
    level = sh.floor
    for r in rows[3:]:
        first = r[0]
        if first in (None, ""):
            continue
        s = str(first).strip()
        if s.lower().startswith("grand total"):
            sh.grand_total = _num(r[qcol])
            continue
        cnt = _num(r[cols["count"]]) if "count" in cols and cols["count"] < len(r) else None
        if ":" in s or cnt is None:          # عنوان دور أو مجموع فرعي
            if LEVEL_RE.match(s.split(":")[0]) and ":" not in s:
                level = floor_of_level(s)
            continue
        q = _num(r[qcol]) if qcol < len(r) else None
        if q is None:
            continue
        lv = r[cols["level"]] if "level" in cols and cols["level"] < len(r) else None
        fl = floor_of_level(lv) if lv else (level or "؟")
        typ = str(r[cols["mark"]] if "mark" in cols else r[cols.get("type", 0)] or "").strip()
        if "type" in cols and "mark" in cols and r[cols["type"]]:
            typ = f"{typ} ({str(r[cols['type']]).strip()})"
        if sh.kind in ("plaster_ceiling", "paint_ceiling", "plaster_ceiling_ext", "skirting") and "type" not in cols:
            typ = ""
        sh.rows.append(Row(fl, typ, cnt, q, _num(r[cols["volume"]]) if "volume" in cols else None,
                           _num(r[cols["length"]]) if "length" in cols else None,
                           _num(r[cols["height"]]) if "height" in cols else None))
    sh.signature = hashlib.md5(repr([(x.type, x.count, x.qty) for x in sh.rows]).encode()).hexdigest()
    return sh


def read_workbook(path: str) -> list[Sheet]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    try:
        return [read_sheet(ws) for ws in wb.worksheets]
    finally:
        wb.close()


def summarize(sheets: list[Sheet]) -> dict[tuple[str, str], dict[str, float]]:
    """{(البند، النوع): {الدور: الكمية}}."""
    out: dict[tuple[str, str], dict[str, float]] = {}
    for sh in sheets:
        if not sh.kind:
            continue
        for r in sh.rows:
            d = out.setdefault((sh.kind, r.type), {})
            d[r.floor] = d.get(r.floor, 0.0) + r.qty
    return out


def _floor_key(f: str):
    return (FLOOR_ORDER.index(f) if f in FLOOR_ORDER else 99, f)


def floors_in(summary) -> list[str]:
    return sorted({f for d in summary.values() for f in d}, key=_floor_key)


def review(sheets: list[Sheet], tol: float = 0.005) -> list[str]:
    """ملاحظات مراجعة على الشيتات."""
    notes: list[str] = []
    for sh in sheets:
        if not sh.kind:
            notes.append(f"{sh.name}: نوع البند مش واضح من العنوان «{sh.title}»؛ اتساب.")
            continue
        if not sh.rows:
            notes.append(f"{sh.name}: مفيش صفوف كميات.")
            continue
        if sh.grand_total is None:
            notes.append(f"{sh.name}: مفيش Grand total (أو قيمته فاضية)؛ المجموع المحسوب {sh.total:.2f}.")
        elif abs(sh.total - sh.grand_total) > max(0.5, tol * sh.grand_total):
            notes.append(f"{sh.name}: مجموع الصفوف {sh.total:.2f} لا يساوي Grand total {sh.grand_total:.2f}.")
        got = {r.floor for r in sh.rows}
        if sh.floor and sh.floor not in got:
            notes.append(f"{sh.name}: العنوان بيقول دور {sh.floor} والـ Level في الجدول {', '.join(sorted(got))}؛ "
                         f"الكمية اتحسبت على الـ Level.")
        varies = sum(1 for r in sh.rows if r.height is None and sh.kind in ("doors", "windows"))
        if varies:
            notes.append(f"{sh.name}: {varies} صف ارتفاعه <varies>؛ المساحة مأخوذة من الجدول زي ما هي.")
    groups: dict[tuple[str, str], list[Sheet]] = {}
    for sh in sheets:
        if sh.kind and sh.rows:
            groups.setdefault((sh.kind, sh.signature), []).append(sh)
    s = summarize(sheets)
    walls = {f: sum(d.get(f, 0) for (k, _), d in s.items() if k == "walls") for f in floors_in(s)}
    for (kind, _), same in groups.items():
        floors = sorted({x.floor for x in same if x.floor}, key=_floor_key)
        if len(same) < 2 or len(floors) < 2 or len(same[0].rows) < 5:
            continue
        w = [walls.get(f, 0) for f in floors]
        if min(w) and (max(w) - min(w)) / max(w) < 0.01:
            continue                      # أدوار متكررة: الحوائط نفس الكمية، فالتطابق طبيعي
        names = " و ".join(f"{x.name} ({x.floor})" for x in same)
        wtxt = "، ".join(f"{f}: {walls.get(f, 0):.0f}" for f in floors)
        notes.append(f"{KIND_NAME[kind][0]}: {names} متطابقين صف بصف، مع إن الحوائط مختلفة ({wtxt} م²)؛ "
                     f"غالباً شيت منسوخ.")
    for fl in floors_in(s):
        pl = sum(d.get(fl, 0) for (k, _), d in s.items() if k == "plaster_wall")
        pa = sum(d.get(fl, 0) for (k, _), d in s.items() if k == "paint_wall")
        if pa > pl * 1.01 and pl:
            notes.append(f"دور {fl}: دهان الحوائط {pa:.1f} م² أكبر من محارتها {pl:.1f} م².")
        cp = sum(d.get(fl, 0) for (k, _), d in s.items() if k == "plaster_ceiling")
        cd = sum(d.get(fl, 0) for (k, _), d in s.items() if k == "paint_ceiling")
        if cp and cd < 0.2 * cp:
            notes.append(f"دور {fl}: دهان الأسقف {cd:.1f} م² أقل من 20% من محارة الأسقف {cp:.1f} م²؛ "
                         f"تأكد إن الباقي سقف معلق.")
    return notes
