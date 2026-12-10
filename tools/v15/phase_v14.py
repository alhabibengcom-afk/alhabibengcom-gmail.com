# Dec 2026 (leasing guide v14): "operating now" = hotel & leisure; mall Phase 1 = June 2027 (was "phase two");
# mall Phase 2 = December 2027 (was "phase three"). The hypermarket is leased and opens with Phase 1.
import re, sys
SPECIFIC = [
 # hypermarket moved to the June phase
 ('المرحلة الثالثة · هايبر ماركت الحبيب', '@P1@ · الهايبر ماركت'), ('المرحلة الثالثة · الهايبر ماركت', '@P1@ · الهايبر ماركت'),
 ('Phase three · the hypermarket', '@E1@ · the hypermarket'), ('Phase 3 · Al-Habeeb Hypermarket', '@E1@ · Hypermarket'), ('Phase 3 · Hypermarket', '@E1@ · Hypermarket'),
 ('(المرحلة الثالثة)', '(@P1@)'), ('(phase three)', '(@e1@)'),
 # the operating hotel & leisure building
 ('والمرحلة الأولى قيد التشغيل والافتتاح الرسمي', 'ومبنى الفندق والترفيه يعمل الآن والافتتاح الرسمي'),
 ('المرحلة الأولى قيد التشغيل · الافتتاح الرسمي', 'يعمل الآن · الافتتاح الرسمي'),
 ('المرحلة الأولى قيد التشغيل، والافتتاح الرسمي', 'الفندق والترفيه يعمل الآن، والافتتاح الرسمي'),
 ('المرحلة الأولى قيد التشغيل', 'الفندق والترفيه يعمل الآن'), ('المرحلة الأولى تعمل بالفعل', 'الفندق والترفيه يعمل الآن'),
 ('المرحلة الأولى · الفندق والأنشطة الترفيهية', 'يعمل الآن · الفندق والترفيه'), ('المرحلة الأولى · الفندق والترفيه', 'يعمل الآن · الفندق والترفيه'),
 ('والمرحلة الأولى كما نُفّذت', 'ومبنى الفندق والترفيه كما نُفّذ'), ('المرحلة الأولى كما نُفّذت', 'مبنى الفندق والترفيه كما نُفّذ'),
 ('المرحلة الأولى كما صمّمتها', 'مبنى الفندق والترفيه كما صمّمته'),
 ('Phase one is already open', 'The hotel and leisure building is operating now'), ('Phase one is in operation', 'The hotel and leisure building is operating now'),
 ('phase one is in operation', 'the hotel and leisure building is operating now'), ('Phase one is open', 'Hotel & leisure operating now'),
 ('Phase one in operation', 'Operating now'), ('Phase 1 · Hotel & entertainment', 'Operating now · Hotel & leisure'), ('Phase 1 · Hotel and leisure', 'Operating now · Hotel & leisure'),
 ('PHASE ONE', 'OPERATING NOW'),
 ('في المرحلة الأولى من هابينس بلازا', 'في هابينس بلازا'), ('مبنى الفندق والترفيه في المرحلة الأولى', 'مبنى الفندق والترفيه'),
 ('واجهة الفندق في المرحلة الأولى', 'واجهة الفندق'),
 ('Main façade of the hotel in Phase 1 of Happiness Plaza', 'Main façade of the hotel at Happiness Plaza'), ('Hotel façade, Phase 1', 'Hotel façade'),
 ('Attractions in Phase 1', 'Attractions operating now'), ('Phase 1 attractions', 'Attractions operating now'),
 ('Phase 1 leisure tours', 'Tours of the venues operating now'), ('Phase 1 tour', 'Tour of the venues operating now'),
 ('Phase 1 opening', 'Opening of the venues operating now'), ('Phase 1 tenant-mix guide', 'Guide to the venues operating now'),
 ('Phase 1 and the developer', 'The operating venues and the developer'), ('stabilise with Phase 1', 'stabilise alongside the venues operating now'),
 ('Activities opening with phase one', 'Venues operating now'), ('Venues opening with phase one', 'Venues operating now'),
 ('designed and built the phase one hotel and leisure building', 'designed and built the hotel and leisure building'),
 ('the phase one leisure venues', 'the leisure venues operating now'), ('alongside the phase one venues', 'alongside the venues operating now'),
 ('and phase one as built', 'and the hotel and leisure building as built'), ('Phase one as built', 'The hotel and leisure building as built'),
 ('Phase one as designed and built by the', 'The hotel and leisure building as designed and built by the'), (' in phase one.', ' operating now.'),
 ('2 · Phase one in operation', '2 · Operating now'),
]
GENERIC_AR = [('لمرحلة الأولى', 'ل@P0@'), ('لمرحلة الثانية', 'ل@P1X@'), ('لمرحلة الثالثة', 'ل@P2@')]
GENERIC_EN = [(r'\bPhase one\b', '@E0@'), (r'\bphase one\b', '@e0@'), (r'\bPhase 1\b', '@E0@'),
              (r'\bPhase two\b', '@E1@'), (r'\bphase two\b', '@e1@'), (r'\bPhase 2\b', '@E1@'), (r'\bPHASE TWO\b', 'PHASE 1'),
              (r'\bPhase three\b', '@E2@'), (r'\bphase three\b', '@e2@'), (r'\bPhase 3\b', '@E2@'), (r'\bPHASE THREE\b', 'PHASE 2')]
FINAL = [('ل@P0@', 'لتشغيل الحالي'), ('@P1@', 'المرحلة الأولى'), ('ل@P1X@', 'لمرحلة الأولى'), ('ل@P2@', 'لمرحلة الثانية'),
         ('@E0@', 'Operating now'), ('@e0@', 'the current operation'), ('@E1@', 'Phase 1'), ('@e1@', 'phase 1'), ('@E2@', 'Phase 2'), ('@e2@', 'phase 2')]
def fix(s):
    for a, b in SPECIFIC: s = s.replace(a, b)
    for a, b in GENERIC_AR: s = s.replace(a, b)
    for a, b in GENERIC_EN: s = re.sub(a, b, s)
    for a, b in FINAL: s = s.replace(a, b)
    return s
if __name__ == '__main__':
    for p in sys.argv[1:]:
        s = open(p, encoding='utf-8').read(); n = fix(s)
        if n != s: open(p, 'w', encoding='utf-8').write(n); print('phased', p)
