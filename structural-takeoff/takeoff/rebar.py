"""أوزان الحديد، تقسيم الأسياخ الطويلة على طول السيخ التجاري، وصف تفريد الحديد."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

STEEL_DENSITY = 7850.0          # kg/m³
STANDARD_DIAMETERS = (6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32)


def unit_weight(dia_mm: float) -> float:
    """وزن المتر الطولي (kg/m) = π Ø² / 4 × 7850."""
    return math.pi * (dia_mm / 1000.0) ** 2 / 4.0 * STEEL_DENSITY


def laps_needed(length_m: float, lap_m: float, stock_m: float) -> int:
    """عدد الوصلات اللازمة لسيخ أطول من السيخ التجاري."""
    if length_m <= stock_m + 1e-9:
        return 0
    if lap_m >= stock_m:
        raise ValueError(f"طول الوصلة {lap_m:.2f} م أكبر من طول السيخ التجاري {stock_m:.2f} م")
    return math.ceil((length_m - stock_m) / (stock_m - lap_m) - 1e-9)


def count_by_spacing(width_m: float, spacing_mm: float) -> int:
    """عدد الأسياخ في عرض معين بمسافة ثابتة (السيخين الطرفيين محسوبين)."""
    if spacing_mm <= 0:
        raise ValueError("المسافة بين الأسياخ لازم تكون أكبر من صفر")
    if width_m <= 0:
        return 0
    return math.floor(width_m / (spacing_mm / 1000.0) + 1e-9) + 1


@dataclass
class BarItem:
    """سطر في جدول تفريد الحديد (BBS)."""
    element: str          # اسم العنصر
    mark: str             # رقم السيخ
    description: str      # تسليح سفلي، كانات...
    dia: float            # mm
    shape: str            # مستقيم / جنش طرف / جنشين / كانة
    segments: list[float] # أطوال أجزاء السيخ (m)
    n_per_element: int
    n_elements: int
    lap_m: float = 0.0    # طول الوصلة المستخدم لو السيخ أطول من التجاري
    n_laps: int = 0
    stock_m: float = 12.0
    notes: list[str] = field(default_factory=list)

    @property
    def shape_length(self) -> float:
        """طول السيخ من الأجزاء (محور السيخ، من غير خصم التكسيح)."""
        return sum(self.segments)

    @property
    def cut_length(self) -> float:
        """طول السيخ الواحد شامل الوصلات (m)."""
        return self.shape_length + self.n_laps * self.lap_m

    @property
    def total_bars(self) -> int:
        return self.n_per_element * self.n_elements

    @property
    def total_length(self) -> float:
        return self.cut_length * self.total_bars

    @property
    def weight(self) -> float:
        return self.total_length * unit_weight(self.dia)

    def apply_laps(self, lap_m: float, stock_m: float) -> None:
        self.stock_m = stock_m
        self.n_laps = laps_needed(self.shape_length, lap_m, stock_m)
        self.lap_m = lap_m if self.n_laps else 0.0


def segments_text(segments: list[float]) -> str:
    return " + ".join(f"{s:.3f}" for s in segments)
