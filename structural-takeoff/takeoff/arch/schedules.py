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
# جداول الإنشائي (العنوان إنجليزي من Revit)
STR_KINDS = [
    ("pc_foundation", "خرسانة عادية تحت القواعد", "m³", ("p.c foundation",)),
    ("pc_foundation", "خرسانة عادية تحت القواعد", "m³", ("pc foundation",)),
    ("rc_foundation", "خرسانة مسلحة قواعد", "m³", ("r.c foundation",)),
    ("rc_foundation", "خرسانة مسلحة قواعد", "m³", ("rc foundation",)),
    ("stairs", "خرسانة سلالم", "m³", ("stair",)),
    ("beams", "خرسانة كمرات", "m³", ("beam",)),
    ("columns", "خرسانة أعمدة", "m³", ("column",)),
    ("slabs", "خرسانة بلاطات", "m³", ("slab schedule",)),
    ("str_walls", "خرسانة حوائط", "m³", ("structural wall",)),
]
KIND_NAME = {k: (n, u) for k, n, u, _ in KINDS + STR_KINDS}
KIND_ORDER = [k for k, *_ in STR_KINDS] + [k for k, *_ in KINDS]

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


def _val(v) -> float | None:
    """رقم بوحدته: "40 cm" → 0.40، "220mm" → 0.22، "3.70 m" → 3.70 (والمساحة/الحجم زي ما هي)."""
    x = _num(v)
    if x is None or isinstance(v, (int, float)):
        return x
    u = str(v).strip()[len(NUM_RE.match(str(v)).group(0)):].strip().lower()
    return x / 100 if u.startswith("cm") else x / 1000 if u.startswith("mm") else x


def kind_of(title: str) -> str | None:
    t = _norm(title).lower()
    for k, _, _, words in STR_KINDS + KINDS:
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
    lv = str(level).strip()
    m = LEVEL_RE.match(lv)
    code = m.group(1) if m else lv
    m2 = re.match(r"^\s*\d{2,3}-STR-(.+)$", lv, re.I)
    if m2:
        code = m2.group(1).strip()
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
    cells: dict = field(default_factory=dict)   # كل الأعمدة كأرقام (للمراجعة)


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
                   "reference level": "level", "base level": "level"}.get(h, h)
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
    if ws.title.strip().lower() == "all schedules":
        sh.kind = None                       # شيت مجمّع: نفس الجداول التانية، ما يتحسبش مرتين
        sh.title = "All Schedules"
        return sh
    hdr, sub = rows[1], rows[2]
    cols = _columns(hdr, sub)
    if "width" in cols and "length" not in cols:
        cols["length"] = cols["width"]
    structural = sh.kind in {k for k, *_ in STR_KINDS}
    if structural:
        qcol = cols.get("total volume", cols.get("volume"))
    else:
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
        if sh.kind in ("beams", "slabs", "str_walls", "stairs") and "type" in cols:
            typ = str(r[cols["type"]] or "").strip()
        else:
            typ = str(r[cols["mark"]] if "mark" in cols else r[cols.get("type", 0)] or "").strip()
            if "type" in cols and "mark" in cols and r[cols["type"]] and sh.kind != "rc_foundation":
                typ = f"{typ} ({str(r[cols['type']]).strip()})"
        if sh.kind in ("plaster_ceiling", "paint_ceiling", "plaster_ceiling_ext", "skirting") and "type" not in cols:
            typ = ""
        cells = {k: _val(r[i]) for k, i in cols.items() if i < len(r)}
        cells["varies"] = any("varies" in str(v) for v in r)
        sh.rows.append(Row(fl, typ, cnt, q, _num(r[cols["volume"]]) if "volume" in cols else None,
                           _num(r[cols["length"]]) if "length" in cols else None,
                           _num(r[cols["height"]]) if "height" in cols else None, cells))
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
    notes += _structural_checks(sheets)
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


SECTION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[*x×]\s*(\d+(?:\.\d+)?)\s*\)?\s*(cm|m)?", re.I)


def _off(a: float, b: float, tol: float = 0.03) -> bool:
    return abs(a - b) > max(0.05, tol * max(abs(a), abs(b)))


def _structural_checks(sheets: list[Sheet]) -> list[str]:
    """مراجعة جداول الإنشائي: الحجم مقابل الأبعاد، والـ Total Volume مقابل العدد × حجم الواحدة، وبروز العادية."""
    out: list[str] = []
    pc: dict[str, tuple[float, float]] = {}
    rc: dict[str, tuple[float, float]] = {}
    for sh in sheets:
        if sh.kind in ("pc_foundation", "rc_foundation"):
            for r in sh.rows:
                c = r.cells
                one, cnt, tot = c.get("volume"), r.count, c.get("total volume")
                if one and tot and cnt and _off(one * cnt, tot):
                    out.append(f"{sh.name}: {r.type} العدد {cnt:g} × {one:.2f} = {one * cnt:.2f} م³ والـ Total Volume "
                               f"{tot:.2f} م³ (فرق {one * cnt - tot:+.2f})؛ غالباً تداخل مع عنصر تاني في الموديل. "
                               f"المحسوب على الـ Total Volume.")
                L, W, t = c.get("length"), c.get("width"), c.get("thickness")
                if one and L and W and t and _off(L * W * t, one):
                    out.append(f"{sh.name}: {r.type} {L:g}×{W:g}×{t:g} = {L * W * t:.2f} م³ والمكتوب {one:.2f}.")
                key = re.sub(r"^(p\.?c|r\.?c)\s*", "", r.type, flags=re.I).split("(")[0].strip()
                if L and W:
                    (pc if sh.kind == "pc_foundation" else rc)[key] = (L, W)
        elif sh.kind == "columns":
            rs = []
            for r in sh.rows:
                c = r.cells
                if c.get("varies") or not all(c.get(k) for k in ("b", "h", "length", "volume")) or not r.count:
                    continue
                rs.append((c["volume"] / (c["b"] * c["h"] * c["length"] * r.count), r))
            over = [(q, r) for q, r in rs if q > 1.03]
            for q, r in over:
                out.append(f"{sh.name}: {r.type} عند {r.floor}: الحجم المكتوب أكبر من B×H×الطول×العدد بـ {q - 1:.0%}.")
            under = [q for q, _ in rs if q < 0.97]
            if under:
                out.append(f"{sh.name}: {len(under)} من {len(rs)} صف حجمهم أقل من B×H×الطول×العدد "
                           f"(النسبة {min(under):.2f}–{max(under):.2f})؛ ده خصم التقاطع مع الكمرات/القواعد في Revit، "
                           f"والمحسوب على الحجم الصافي.")
        elif sh.kind == "slabs":
            eq: dict[str, list[float]] = {}
            for r in sh.rows:
                c = r.cells
                t, ar, v = c.get("thickness"), c.get("area"), c.get("volume")
                if t and ar and v and _off(t * ar, v, 0.05):
                    eq.setdefault(f"{r.type}|{t:g}", []).append(v / ar)
            for k, es in eq.items():
                typ, t = k.rsplit("|", 1)
                out.append(f"{sh.name}: {typ}: {len(es)} صف حجمهم = المساحة × {min(es) * 100:.0f}–{max(es) * 100:.0f} سم "
                           f"بدل {float(t) * 100:.0f} سم؛ غالباً دروب/جزء متداخل مع بلاطة تانية والمحسوب الصافي. "
                           f"اتأكد إن الجزء المخصوم محسوب في البلاطة التانية.")
        elif sh.kind == "beams":
            bad: dict[str, list[float]] = {}
            for r in sh.rows:
                m = SECTION_RE.search(r.type)
                L, v = r.cells.get("cut length"), r.cells.get("volume")
                if not (m and L and v and r.count):
                    continue
                k = 0.01 if (m.group(3) or "cm").lower() == "cm" else 1.0
                a = float(m.group(1)) * k * float(m.group(2)) * k
                ratio = v / (a * L * r.count)
                bad.setdefault("over" if ratio > 1.05 else "net", []).append((ratio, r.type))
            for q, t in bad.get("over", []):
                out.append(f"{sh.name}: {t}: الحجم أكبر من القطاع × الطول بـ {q - 1:.0%}؛ راجع القطاع في اسم النوع.")
            net = [q for q, _ in bad.get("net", [])]
            if net:
                out.append(f"{sh.name}: الحجم صافي بعد خصم تقاطع البلاطات (متوسط {sum(net) / len(net):.2f} من "
                           f"القطاع الكامل، أقل نسبة {min(net):.2f}). المحسوب على الحجم الصافي.")
    for k, (pl, pw) in pc.items():
        if k in rc:
            rl, rw = rc[k]
            px, py = (pl - rl) / 2, (pw - rw) / 2
            if px < 0 or py < 0:
                out.append(f"العادية تحت {k} ({pl:g}×{pw:g}) أصغر من المسلحة ({rl:g}×{rw:g}).")
            elif abs(px - py) > 0.02:
                out.append(f"بروز العادية تحت {k} مش متساوي: {px:.2f} و {py:.2f} م.")
    if pc and rc:
        miss = sorted(set(rc) - set(pc))
        if miss:
            out.append(f"قواعد مسلحة من غير عادية في الجدول: {', '.join(miss)}.")
        extra = sorted(set(pc) - set(rc))
        if extra:
            out.append(f"عادية من غير قاعدة مسلحة بنفس الاسم: {', '.join(extra)}.")
    return out
