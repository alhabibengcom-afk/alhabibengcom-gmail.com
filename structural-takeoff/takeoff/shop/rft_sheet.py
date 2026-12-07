"""لوحة الحديد الإضافي (زي S-MA1-11): كتابة العدد والقطر والتباعد فوق السيخ، والطول تحته.

  S-RFT-LBL : "12T12@100" و "L=3240" (كتابتين منفصلتين)، "(E)" = حديد تعويضي
  S-RFT-BOT : "15T12@300 (BOT.)" و "L=7740" = حديد سفلي إضافي
  S-RFT-TOP / S-RFT-BOT : خطوط الأسياخ (للمراجعة بس؛ الطول المعتمد هو المكتوب)

الطول المكتوب بيتحسب زي ما هو (شامل الجنش لو موجود). وبيطلع كمان ملاحظات مراجعة للرسمة.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass, field

from ..dxf.office import _Sheet
from ..rebar import BarItem
from .slab import parse_mesh

LABEL_LAYERS = ("S-RFT-LBL", "S-RFT-BOT")
BAR_LAYERS = ("S-RFT-TOP", "S-RFT-BOT")
PAIR_MAX = 1.0        # م: أبعد مسافة بين كتابة العدد وكتابة الطول
DRAWN_TOL = 0.25      # م: فرق مسموح بين الطول المكتوب والمرسوم (الجنش)
DRAWN_NEAR = 2.0      # م: نص قطر البحث عن السيخ المرسوم حوالين الكتابة
MIN_SPACING = 50.0    # مم: تباعد أقل من كده غالباً غلطة كتابة
NUM_RE = re.compile(r"^(?P<n>\d+)?\s*T\s*(?P<dia>\d{1,2})\s*@\s*(?P<s>\d+(?:\.\d+)?)\s*(?P<rest>.*)$", re.I)
LEN_RE = re.compile(r"^L\s*=\s*(?P<L>\d+)$", re.I)


@dataclass
class AddBar:
    n: int
    dia: float
    spacing: float
    length: float          # م
    kind: str              # TOP / E / BOT
    label: str
    at: tuple[float, float]


@dataclass
class RftSheet:
    name: str
    bars: list[AddBar] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    mesh: tuple[float, float] | None = None      # الشبكة العامة من ملاحظات اللوحة

    def weight_by_kind(self) -> dict[str, float]:
        from ..rebar import unit_weight
        out: dict[str, float] = defaultdict(float)
        for b in self.bars:
            out[b.kind] += b.n * b.length * unit_weight(b.dia)
        return dict(out)


def is_rft_sheet(path: str) -> bool:
    import ezdxf
    doc = ezdxf.readfile(path)
    return any(e.dxf.layer.upper() == "S-RFT-LBL" for e in doc.modelspace().query("TEXT MTEXT"))


def _segd(p, a, b) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def read_rft_sheet(path: str, units: str | None = None) -> RftSheet:
    warnings: list[str] = []
    sh = _Sheet(path, units, warnings)
    out = RftSheet(sh.name)
    texts = [t for lyr in LABEL_LAYERS for t in sh.texts(lyr)]
    notes = [t for t, _ in sh.texts("S-SHEET-TEXT") if "MESH" in t.upper()]
    general = next((g for g in map(parse_mesh, notes) if g), None)
    out.mesh = general
    nums, lens = [], []
    for txt, p in texts:
        if LEN_RE.match(txt):
            lens.append((int(LEN_RE.match(txt).group("L")) / 1000.0, p))
        elif NUM_RE.match(txt):
            nums.append((NUM_RE.match(txt), txt, p))
    # تزويج كل عدد بأقرب طول (الأقرب الأول على مستوى اللوحة كلها)
    pairs = sorted((math.dist(p, q), i, j) for i, (_, _, p) in enumerate(nums) for j, (_, q) in enumerate(lens)
                   if math.dist(p, q) <= PAIR_MAX)
    num_to_len: dict[int, int] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        if i not in num_to_len and j not in used:
            num_to_len[i] = j
            used.add(j)
    segs = [s for lyr in BAR_LAYERS for s in sh.lines(lyr)]
    for i, (m, txt, p) in enumerate(nums):
        rest = m.group("rest").upper()
        if not m.group("n"):
            # كتابة شبكة مستقلة (زي "T10@300" + "TOP & BOT. MESH"): بلّغ لو مختلفة عن الشبكة العامة في الملاحظات

            mesh_tag = any("MESH" in t.upper() and math.dist(p, q) <= PAIR_MAX for t, q in texts)
            if mesh_tag:
                local = (float(m.group("dia")), float(m.group("s")))
                if general and local != general:
                    out.findings.append(f"شبكة مختلفة «{txt}» عند ({p[0]:.2f}, {p[1]:.2f}) غير الشبكة العامة "
                                        f"T{general[0]:g}@{general[1]:g}؛ الحصر بيحسب شبكة واحدة، فراجع حدود "
                                        f"المنطقة دي وضيف الفرق يدوي.")
                continue
            if "MESH" not in rest:
                out.findings.append(f"«{txt}» عند ({p[0]:.2f}, {p[1]:.2f}): من غير عدد أسياخ؛ ما اتحسبش.")
            continue
        if i not in num_to_len:
            out.findings.append(f"«{txt}» عند ({p[0]:.2f}, {p[1]:.2f}): مفيش طول (L=) جنبه؛ ما اتحسبش.")
            continue
        L, q = lens[num_to_len[i]]
        s = float(m.group("s"))
        kind = "BOT" if "BOT" in rest else ("E" if "(E)" in rest.replace(" ", "") else "TOP")
        bar = AddBar(int(m.group("n")), float(m.group("dia")), s, L, kind, f"{txt}  L={L * 1000:.0f}", p)
        out.bars.append(bar)
        if s < MIN_SPACING:
            out.findings.append(f"«{txt}» عند ({p[0]:.2f}, {p[1]:.2f}): التباعد {s:g} مم غالباً غلطة كتابة "
                                f"(يمكن {s * 10:g})؛ الوزن محسوب بالعدد المكتوب.")
        mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
        near = [math.dist(*sg) for sg in segs if _segd(mid, *sg) <= DRAWN_NEAR]
        if segs and not any(-0.01 <= L - ln <= DRAWN_TOL for ln in near):
            out.findings.append(f"«{txt} L={L * 1000:.0f}» عند ({p[0]:.2f}, {p[1]:.2f}): مفيش سيخ مرسوم "
                                f"بنفس الطول جنب الكتابة؛ راجع الطول.")
    for j, (L, q) in enumerate(lens):
        if j not in used:
            out.findings.append(f"«L={L * 1000:.0f}» عند ({q[0]:.2f}, {q[1]:.2f}): طول من غير عدد أسياخ جنبه.")
    out.findings += warnings
    return out


KIND_TXT = {"TOP": "حديد إضافي علوي", "E": "حديد تعويضي (E)", "BOT": "حديد إضافي سفلي"}


def rft_bbs(sheet: RftSheet, element: str, stock_m: float = 12.0, lap_m: float = 0.5) -> list[BarItem]:
    """سطور BBS: الأسياخ اللي ليها نفس النوع والقطر والطول بتاخد رقم واحد (A01، E01، BB01)."""
    groups: dict[tuple, list[AddBar]] = defaultdict(list)
    for b in sheet.bars:
        groups[(b.kind, b.dia, round(b.length, 3))].append(b)
    prefix = {"TOP": "A", "E": "E", "BOT": "BB"}
    counters: dict[str, int] = defaultdict(int)
    items = []
    for (kind, dia, L), bs in sorted(groups.items(), key=lambda kv: (kv[0][0], -kv[0][1], -kv[0][2])):
        counters[kind] += 1
        it = BarItem(element, f"{prefix[kind]}{counters[kind]:02d}", f"{KIND_TXT[kind]} T{dia:g}", dia, "مستقيم",
                     [L], sum(b.n for b in bs), 1)
        it.apply_laps(lap_m, stock_m)
        it.notes.append(" + ".join(b.label for b in bs[:6]) + (" …" if len(bs) > 6 else ""))
        items.append(it)
    return items
