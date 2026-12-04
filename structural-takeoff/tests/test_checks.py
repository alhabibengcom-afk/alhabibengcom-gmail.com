"""مراجعة تفاصيل تسليح البلاطة — قيم محسوبة يدوياً (T10@300، بلاطة 220 مم، غطاء 25، وصلة 500)."""
import math

import pytest

from takeoff.checks import check_slab_mesh
from takeoff.codes import CodeRules


def _get(checks):
    return {c.item: c for c in checks}


def test_aci_pt_slab():
    c = _get(check_slab_mesh(CodeRules("ACI", 35, 420), 0.22, 10, 300, 25, 0.5, pt=True))
    assert c["أقصى مسافة (علوي فوق الأعمدة)"].ok and c["أقصى مسافة (علوي فوق الأعمدة)"].ref.verified
    # ld = 420/(2.1 √35) × 10 = 338 مم؛ Class B = 1.3 ld = 439 مم. السيخ العلوي تحته أقل من 300 مم → ψt = 1
    lap = 1.3 * 420 / (2.1 * math.sqrt(35)) * 10
    assert c["طول الوصلة (علوي)"].required == f"{lap:.0f} مم" and c["طول الوصلة (علوي)"].ok
    assert "أقل تسليح (لكل اتجاه)" not in c          # في البوست تنشن محتاج Acf و Nc (Table 8.6.2.3)


def test_aci_rc_slab_spacing_and_min_steel():
    c = _get(check_slab_mesh(CodeRules("ACI", 35, 420), 0.22, 10, 300, 25, 0.5, layers="B"))
    assert c["أقصى مسافة"].required == "440 مم" and c["أقصى مسافة"].ok       # min(2h, 450)
    # 0.0018 × 1000 × 220 = 396 > π×10²/4 × 1000/300 = 262 مم²/م
    assert c["أقل تسليح (لكل اتجاه)"].required == "396 مم²/م" and not c["أقل تسليح (لكل اتجاه)"].ok


def test_ecp_slab():
    c = _get(check_slab_mesh(CodeRules("ECP", 35, 400), 0.22, 10, 300, 25, 0.5))
    assert c["أقل تسليح (لكل اتجاه)"].required == "330 مم²/م"
    assert not c["أقصى مسافة (رئيسي)"].ok and c["أصغر قطر"].ok
    # fbu = 0.30√(35/1.5)؛ Ld = 0.75 × (400/1.15) × 10 / (4 fbu) = 450 مم؛ الوصلة 1.3 Ld = 585 مم
    fbu = 0.30 * math.sqrt(35 / 1.5)
    assert c["طول الوصلة (سفلي)"].required == f"{1.3 * 0.75 * 400 / 1.15 * 10 / (4 * fbu):.0f} مم"
    assert not c["طول الوصلة (سفلي)"].ok
    assert all(not x.ref.verified for x in c.values())      # النسخة المتاحة من الكود مشوهة


def test_deep_slab_top_bar_factor():
    c = _get(check_slab_mesh(CodeRules("ACI", 35, 420), 0.40, 10, 200, 25, 0.5))
    assert c["طول الوصلة (علوي)"].required == f"{1.3 * 1.3 * 420 / (2.1 * math.sqrt(35)) * 10:.0f} مم"
    assert not c["طول الوصلة (علوي)"].ok and c["طول الوصلة (سفلي)"].ok
