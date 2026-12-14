"""نظام تسليح البلاطات: شبكة كاملة سفلية وعلوية في الاتجاهين + حديد إضافي بين أسياخ الشبكة حيث يلزم.

مصدر واحد للمشروع كله (design.py / drawings.py / boq.py) عشان الرقم ميختلفش بين المذكرة واللوحات والحصر.
"""
import math

MESH = {"bottom": (5, 12), "top": (5, 10)}   # (عدد الأسياخ/م، القطر مم)
ADD_N = (5, 10)                              # إضافي بين أسياخ الشبكة: 5/م (كل 200) أو 10/م (كل 100)
ADD_DIA = (10, 12, 14, 16, 18, 20)


def bar_area(d):
    return math.pi * d * d / 4


def mesh_as(face):
    n, d = MESH[face]
    return n * bar_area(d)


def mesh_txt(face):
    n, d = MESH[face]
    return f"{n}Ø{d}/m"


def mesh_spacing(face):
    return 1000 / MESH[face][0]


def add_bars(req, face):
    """(نص الإضافي أو None، مساحة الإضافي mm²/m، المساحة الكلية المنفذة mm²/m)."""
    base = mesh_as(face)
    extra = req - base
    if extra <= 1:
        return None, 0.0, base
    for n in ADD_N:
        for d in ADD_DIA:
            a = n * bar_area(d)
            if a >= extra:
                return f"+{n}Ø{d}/m", a, base + a
    a = 10 * bar_area(20)
    return "+10Ø20/m", a, base + a
