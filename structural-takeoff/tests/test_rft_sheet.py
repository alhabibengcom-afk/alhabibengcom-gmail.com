"""لوحة الحديد الإضافي (S-MA1-11): تزويج الكتابات، الأنواع، وملاحظات المراجعة — قيم محسوبة يدوياً."""
import ezdxf
import pytest

from takeoff.rebar import unit_weight
from takeoff.shop.rft_sheet import read_rft_sheet, rft_bbs


def _t(msp, layer, txt, at, rot=0):
    msp.add_text(txt, dxfattribs={"layer": layer, "height": 0.22, "insert": at, "rotation": rot})


def _bar(msp, layer, a, b):
    msp.add_line(a, b, dxfattribs={"layer": layer})


@pytest.fixture
def sheet(tmp_path):
    doc = ezdxf.new(setup=False)
    m = doc.modelspace()
    m.add_line((0, 0), (40, 0), dxfattribs={"layer": "S-SLAB-EDGE"})
    _t(m, "S-SHEET-TEXT", "1. TOP & BOTTOM MESH T10@300 both ways over the whole slab.", (0, -5))
    # 12T12@100 L=3240 فوق سيخ مرسوم بنفس الطول
    _t(m, "S-RFT-LBL", "12T12@100", (1, 0.4)); _t(m, "S-RFT-LBL", "L=3240", (1, 0.0))
    _bar(m, "S-RFT-TOP", (0, 0.2), (3.24, 0.2))
    # تعويضي (E) بتباعد غلط 12.5، وسيخ مرسوم أقصر بجنش 0.15
    _t(m, "S-RFT-LBL", "24T16@12.5 (E)", (10, 0.4)); _t(m, "S-RFT-LBL", "L=6110", (10, 0.0))
    _bar(m, "S-RFT-TOP", (9, 0.2), (14.96, 0.2))
    # رأسي (دوران 90) والطول على يمينه
    _t(m, "S-RFT-LBL", "5T12@275", (20, 1), 90); _t(m, "S-RFT-LBL", "L=1810", (19.6, 1), 90)
    _bar(m, "S-RFT-TOP", (19.8, 0), (19.8, 1.81))
    # سفلي إضافي
    _t(m, "S-RFT-BOT", "15T12@300 (BOT.)", (25, 5)); _t(m, "S-RFT-BOT", "L=7740", (25, 4.6))
    _bar(m, "S-RFT-BOT", (21, 4.8), (28.74, 4.8))
    # من غير طول، ومن غير عدد، وطول من غير سيخ مرسوم، وشبكة منطقة مختلفة
    _t(m, "S-RFT-LBL", "8T16@150", (30, 10))
    _t(m, "S-RFT-LBL", "T16@150", (35, 20)); _t(m, "S-RFT-LBL", "TOP & BOT. MESH", (35, 19.5))
    _t(m, "S-RFT-LBL", "T10@300", (35, 25)); _t(m, "S-RFT-LBL", "TOP & BOT. MESH", (35, 24.5))
    _t(m, "S-RFT-LBL", "12T12@100", (5, 10)); _t(m, "S-RFT-LBL", "L=840", (5, 9.6))
    p = tmp_path / "S-11.dxf"
    doc.saveas(p)
    return p


def test_read_rft_sheet(sheet):
    s = read_rft_sheet(str(sheet))
    assert s.mesh == (10, 300)
    got = sorted((b.label, b.kind, b.n, b.dia, b.length) for b in s.bars)
    assert got == sorted([("12T12@100  L=3240", "TOP", 12, 12, 3.24), ("24T16@12.5 (E)  L=6110", "E", 24, 16, 6.11),
                          ("5T12@275  L=1810", "TOP", 5, 12, 1.81), ("15T12@300 (BOT.)  L=7740", "BOT", 15, 12, 7.74),
                          ("12T12@100  L=840", "TOP", 12, 12, 0.84)])
    w = s.weight_by_kind()
    assert w["E"] == pytest.approx(24 * 6.11 * unit_weight(16))
    assert w["TOP"] == pytest.approx((12 * 3.24 + 5 * 1.81 + 12 * 0.84) * unit_weight(12))
    f = "\n".join(s.findings)
    assert "12.5 مم غالباً غلطة" in f and "«8T16@150»" in f and "مفيش طول" in f
    assert "L=840" in f and "L=3240" not in f and "L=6110" not in f       # الجنش جوه السماحية
    assert "شبكة مختلفة «T16@150»" in f and "«T10@300»" not in f


def test_rft_bbs_marks(sheet):
    items = {i.mark: i for i in rft_bbs(read_rft_sheet(str(sheet)), "بلاطة")}
    assert set(items) == {"A01", "A02", "A03", "E01", "BB01"}
    assert items["E01"].total_bars == 24 and items["E01"].cut_length == pytest.approx(6.11)
    assert items["BB01"].description.startswith("حديد إضافي سفلي")


def test_slab_shop_with_rft_sheet(sheet, tmp_path):
    from openpyxl import load_workbook
    from takeoff.shop.run import slab_shop
    doc = ezdxf.new(setup=False)
    pts = [(0, 0), (10, 0), (10, 6), (0, 6)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        doc.modelspace().add_line(a, b, dxfattribs={"layer": "S-SLAB-EDGE"})
    plan = tmp_path / "S-01.dxf"
    doc.saveas(plan)
    r = slab_shop([str(plan), str(sheet)], str(tmp_path / "o.dxf"), str(tmp_path / "o.xlsx"), layers="B")
    assert r.extra_count == 5 and any("غلطة" in f for f in r.findings)
    wb = load_workbook(tmp_path / "o.xlsx")
    assert "مراجعة الرسمة" in wb.sheetnames
    with pytest.raises(ValueError, match="لوحة الأبعاد"):
        slab_shop([str(sheet)], str(tmp_path / "x.dxf"))
