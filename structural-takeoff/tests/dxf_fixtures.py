"""رسومات DXF تجريبية بتتعمل وقت الاختبار (مفيش ملفات حقيقية في المستودع)."""
import math

import ezdxf


def rect(msp, x, y, w, h, layer="0", angle=0.0):
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in ((0, 0), (w, 0), (w, h), (0, h))]
    return msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def text(msp, s, x, y, layer="TEXT", h=15):
    msp.add_text(s, dxfattribs={"layer": layer, "height": h}).set_placement((x, y))


def build_plan(path, units_code=5):
    """رسمة بالسنتيمتر ($INSUNITS=5) من غير نظام layers:

    - 4 أعمدة C1 25×50 على layer 0، الاسم جوه العمود.
    - عمود C1 جوه بلوك على layer STR، وعمود C1 مايل 45°.
    - 2 عمود C2 30×60 الاسم برا العمود بـ 20 سم، وجنب واحد منهم أبعاد مكتوبة غلط (30x70).
    - 2 قاعدة F1 200×180 على S-FOOTING، وقاعدة من غير اسم 220×220.
    - كمرة B1 25×450 على layer 0.
    - إطار اللوحة، وخطوط متفرقة، وبولي لاين مفتوح، ومستطيل بقوس: مفيش حاجة منهم تتحسب.
    """
    doc = ezdxf.new("R2013")
    doc.header["$INSUNITS"] = units_code
    msp = doc.modelspace()
    for i in range(4):
        x = i * 400
        rect(msp, x, 0, 25, 50)
        text(msp, "C1", x + 5, 20)
    text(msp, "25x50", 5, 60)

    blk = doc.blocks.new("COL25")
    rect(blk, 0, 0, 25, 50, layer="0")
    msp.add_blockref("COL25", (1600, 0), dxfattribs={"layer": "STR"})
    text(msp, "C1", 1605, 20)
    rect(msp, 2000, 0, 25, 50, angle=45)
    text(msp, "C1", 1990, 25)

    for i in range(2):
        x = i * 400
        rect(msp, x, 800, 30, 60)
        text(msp, "C2", x + 50, 820)
    text(msp, "30x70", -20, 870)

    for i in range(2):
        x = i * 500
        rect(msp, x, 2000, 200, 180, layer="S-FOOTING")
        text(msp, "F1", x + 90, 2090)
    rect(msp, 1200, 2000, 220, 220, layer="S-FOOTING")

    rect(msp, 0, 3000, 450, 25)
    text(msp, "B1", 200, 3030)

    rect(msp, -500, -500, 4200, 4200, layer="FRAME")                 # إطار اللوحة
    msp.add_lwpolyline([(0, 4000), (100, 4000), (100, 4100)], dxfattribs={"layer": "0"})   # مفتوح
    msp.add_lwpolyline([(500, 4000, 0, 0, 0.5), (600, 4000), (600, 4100), (500, 4100)], format="xyseb",
                       close=True)                                    # فيه قوس
    msp.add_line((0, 5000), (1000, 5000))
    msp.add_circle((300, 300), 20)
    text(msp, "PLAN", 0, 4500)
    doc.saveas(path)
    return path
