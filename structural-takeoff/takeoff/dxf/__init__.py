"""استيراد رسومات AutoCAD (DXF): layers، الكتابة، والتحديد اليدوي."""
from .reader import Drawing, Rect, Text, read_dxf
from .recognize import (
    DEFAULT_LAYER_MAP, STANDARD_LAYERS, Candidate, assign_manual, group_candidates, groups_to_elements, recognize,
)
from .template import write_template

__all__ = ["Drawing", "Rect", "Text", "read_dxf", "Candidate", "recognize", "assign_manual", "group_candidates",
           "groups_to_elements", "DEFAULT_LAYER_MAP", "STANDARD_LAYERS", "write_template"]
