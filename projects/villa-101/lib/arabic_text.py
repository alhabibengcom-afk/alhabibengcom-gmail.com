"""نص عربي للـ DXF: مُشكَّل وبالترتيب المرئي (AutoCAD TEXT مفيهوش محرك bidi)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arabic_reshaper  # noqa: E402
from bidi_legacy.algorithm import get_display  # noqa: E402

_AR = re.compile('[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]')
_RS = arabic_reshaper.ArabicReshaper(configuration={'delete_harakat': True, 'support_ligatures': True})


def has_ar(s):
    return bool(_AR.search(str(s)))


def visual(s):
    return "\n".join(get_display(_RS.reshape(ln), base_dir='R') if has_ar(ln) else ln for ln in str(s).split("\n"))
