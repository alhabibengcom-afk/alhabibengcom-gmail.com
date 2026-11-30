# 30 Nov 2026: owner asked to drop "محمّلة" and "gross/loaded" wording; the area is simply "مساحة الوحدة م²" / "Unit area m²".
import re, sys
AR = [
 ('المساحات محمّلة، والإيجار يُحتسب على المساحة المحمّلة.', 'الإيجار يُحتسب على مساحة الوحدة.'),
 ('المساحات محملة، والإيجار يُحسب عليها.', 'الإيجار يُحسب على مساحة الوحدة.'),
 ('المساحات محملة وفق التقسيم المعدّل', 'المساحات وفق التقسيم المعدّل'),
 ('والمساحات المذكورة مساحات محمّلة', 'والمساحات المذكورة هي مساحات الوحدات'),
 ('بمساحة محمّلة إجمالية', 'بمجموع مساحات'),
 ('مساحة محمّلة للوحدة', 'مساحة الوحدة'),
 ('مساحة محمّلة متاحة', 'مساحة متاحة'),
 ('مساحة تجارية محملة', 'مساحة تجارية'),
 (' م² محمّلة', ' م²'), ('م² محمّلة', 'م²'),
 ('المحمّلة م²', 'مساحة الوحدة م²'),
 ('المساحة الإجمالية المعلنة', 'مساحة الوحدة المعلنة'),
 ('المساحات الإجمالية وفق لوحة التأجير', 'مساحات الوحدات وفق لوحة التأجير'),
 ('المساحة المحمّلة', 'مساحة الوحدة'), ('المساحة المحملة', 'مساحة الوحدة'),
 ('مساحة محمّلة', 'مساحة الوحدة'), ('مساحة محملة', 'مساحة الوحدة'),
]
EN = [
 ('All areas are loaded areas; rent is charged on the loaded area.', 'Rent is charged on the unit area.'),
 ('Loaded area (rent basis)', 'Unit area (rent basis)'), ('Loaded m²', 'Unit area m²'),
 ('m² loaded in total', 'm² in total'), (' m² loaded', ' m²'), ('loaded retail area', 'retail area'),
 ('Gross areas per the leasing plan', 'Unit areas per the leasing plan'),
 ('Loaded area', 'Unit area'), ('loaded area', 'unit area'), ('Gross area', 'Unit area'), ('gross area', 'unit area'),
]
def fix(s):
    for a, b in AR + EN: s = s.replace(a, b)
    return s
if __name__ == '__main__':
    for p in sys.argv[1:]:
        s = open(p, encoding='utf-8').read(); n = fix(s)
        if n != s: open(p, 'w', encoding='utf-8').write(n); print('fixed', p)
