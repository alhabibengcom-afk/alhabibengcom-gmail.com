"""قواعد الكود اللي بيحتاجها الحصر: طول التماسك، طول الوصلة، الجنش، جنش الكانة.

أي رقم من الكود مكتوب هنا بس، ومعاه مرجعه (Ref). القيم اللي verified=False
اتاخدت من نص OCR مشوه أو من المعرفة العامة بالكود، ولازم تتراجع على الأصل.
ملف Excel بيطبع كل مرجع اتستخدم في الحساب، والقيم اللي محتاجة مراجعة.

الوحدات هنا: mm و N/mm² (MPa).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ref:
    clause: str
    code: str
    verified: bool = True
    note: str = ""

    def __str__(self) -> str:
        s = f"{self.code} — {self.clause}"
        if not self.verified:
            s += " ⚠️ تحقق من الأصل"
        return s


# ------------------------------------------------------------ ECP 203-2020
ECP = "ECP 203-2020"
ECP_GAMMA_S = 1.15
ECP_GAMMA_C = 1.5
ECP_FBU = 0.30            # fbu = 0.30 √(fcu/γc) معادلة 4-67
ECP_BETA_DEFORMED = 0.75  # أسياخ ذات نتوءات، جدول 4-8
ECP_ETA_TOP = 1.3         # أسياخ أفقية في الشد وتحتها أكثر من 300 مم خرسانة
ECP_LD_MIN_DIA, ECP_LD_MIN_ABS = 40.0, 300.0
ECP_LAP_TENSION = 1.3     # بند 4-2-5-4-1-ج (الحالة العامة، أحوط من بند ب)
ECP_HOOK_90 = 12.0        # امتداد الجنش 90° بعد التكسيح (×Ø)
ECP_STIRRUP_HOOK, ECP_STIRRUP_HOOK_MIN = 6.0, 75.0

REF_ECP_LD = Ref("بند 4-2-5-1-ب معادلة 4-66 و 4-67: Ld = α β η (fy/γs) Ø / (4 fbu)، fbu = 0.30√(fcu/γc)", ECP,
                 False, "β = 0.75 من جدول 4-8 (الجدول مشوه في الـ OCR)، α = 1 للطرف المستقيم")
REF_ECP_LD_MIN = Ref("بند 4-2-5-1-ج: Ld ≥ 40Ø و 300 مم للأسياخ ذات النتوءات", ECP, False, "الأرقام مشوهة في الـ OCR")
REF_ECP_ETA = Ref("بند 4-2-5-1-ب: η = 1.3 للأسياخ العلوية في الشد", ECP, False, "الرقم مشوه في الـ OCR")
REF_ECP_LAP_T = Ref("بند 4-2-5-4-1-ب و ج: وصلة الشد = 1.3 Ld (أو Ld لو الوصلات بالتبادل و As ≥ 2 As مطلوب)", ECP,
                    False, "معامل 1.3 مقروء من OCR مشوه؛ البرنامج بياخد الحالة الأحوط")
REF_ECP_LAP_C = Ref("بند 4-2-5-4-1-د: وصلة الضغط = Ld", ECP)
REF_ECP_HOOK = Ref("بند 4-2-5 / باب 7: الجنش القياسي 90° بامتداد 12Ø", ECP, False, "قيمة عامة؛ راجع تفاصيل الجنش في الكود")
REF_ECP_STIRRUP = Ref("باب 7: جنش الكانة 135° بامتداد 6Ø ولا يقل عن 75 مم", ECP, False, "قيمة عامة؛ راجعها على الكود")

# ------------------------------------------------------------ ACI 318-19
ACI = "ACI 318-19"
ACI_SQRT_FC_MAX = 8.3     # 25.4.1.4
ACI_LD_MIN = 300.0
ACI_LAP_CLASS_B = 1.3
ACI_HOOK_90 = 12.0
ACI_STIRRUP_HOOK, ACI_STIRRUP_HOOK_MIN = 6.0, 75.0

REF_ACI_LD = Ref("25.4.2.3 (Table): ld = fy ψt ψe ψg / (2.1 λ √f'c) db لـ db ≤ 19 مم، و /1.7 للأكبر، ≥ 300 مم", ACI,
                 False, "ψe = 1 (أسياخ غير مدهونة)، λ = 1 (خرسانة عادية)")
REF_ACI_PSI_T = Ref("Table 25.4.2.5: ψt = 1.3 للأسياخ العلوية", ACI, False)
REF_ACI_LAP_T = Ref("Table 25.5.2.1: وصلة الشد Class B = 1.3 ld ≥ 300 مم", ACI, False)
REF_ACI_LAP_C = Ref("25.5.5.1: وصلة الضغط = 0.071 fy db (fy ≤ 420) أو (0.13 fy − 24) db، ≥ 300 مم", ACI, False)
REF_ACI_HOOK = Ref("Table 25.3.1: جنش 90° بامتداد 12db", ACI, False)
REF_ACI_STIRRUP = Ref("Table 25.3.2: جنش الكانة 135° بامتداد 6db ≥ 75 مم", ACI, False)

REF_OVERRIDE = Ref("قاعدة المكتب: طول الوصلة مدخل من المستخدم كمضاعف للقطر", "إعداد المشروع")


@dataclass
class CodeRules:
    """قواعد الكود لمشروع واحد. بتسجل كل مرجع اتستخدم في `used`."""
    code: str                 # "ECP" أو "ACI"
    concrete_strength: float  # fcu للمصري، f'c للأمريكي (N/mm²)
    fy: float
    lap_override: float | None = None   # لو اتحدد: الوصلة = lap_override × Ø
    used: dict[str, Ref] = field(default_factory=dict)

    def __post_init__(self):
        if self.code not in ("ECP", "ACI"):
            raise ValueError(f"الكود لازم يكون ECP أو ACI، مش {self.code!r}")
        if self.concrete_strength <= 0 or self.fy <= 0:
            raise ValueError("مقاومة الخرسانة و fy لازم يكونوا أكبر من صفر")

    @property
    def name(self) -> str:
        return ECP if self.code == "ECP" else ACI

    def _use(self, ref: Ref) -> None:
        self.used[str(ref)] = ref

    # --------------------------------------------------- طول التماسك (mm)
    def development_length(self, dia: float, top: bool = False) -> float:
        if self.code == "ECP":
            fbu = ECP_FBU * math.sqrt(self.concrete_strength / ECP_GAMMA_C)
            eta = ECP_ETA_TOP if top else 1.0
            ld = 1.0 * ECP_BETA_DEFORMED * eta * (self.fy / ECP_GAMMA_S) * dia / (4 * fbu)
            self._use(REF_ECP_LD)
            self._use(REF_ECP_LD_MIN)
            if top:
                self._use(REF_ECP_ETA)
            return max(ld, ECP_LD_MIN_DIA * dia, ECP_LD_MIN_ABS)
        sqrt_fc = min(math.sqrt(self.concrete_strength), ACI_SQRT_FC_MAX)
        psi_t = 1.3 if top else 1.0
        psi_g = 1.0 if self.fy <= 420 else (1.15 if self.fy <= 550 else 1.3)
        k = 2.1 if dia <= 19 else 1.7
        self._use(REF_ACI_LD)
        if top:
            self._use(REF_ACI_PSI_T)
        return max(self.fy * psi_t * psi_g / (k * sqrt_fc) * dia, ACI_LD_MIN)

    # --------------------------------------------------- طول الوصلة (mm)
    def lap_length(self, dia: float, top: bool = False, compression: bool = False) -> float:
        if self.lap_override:
            self._use(REF_OVERRIDE)
            return self.lap_override * dia
        if self.code == "ECP":
            ld = self.development_length(dia, top=top and not compression)
            if compression:
                self._use(REF_ECP_LAP_C)
                return ld
            self._use(REF_ECP_LAP_T)
            return ECP_LAP_TENSION * ld
        if compression:
            self._use(REF_ACI_LAP_C)
            k = 0.071 * self.fy if self.fy <= 420 else 0.13 * self.fy - 24
            return max(k * dia, 300.0)
        self._use(REF_ACI_LAP_T)
        return max(ACI_LAP_CLASS_B * self.development_length(dia, top=top), 300.0)

    # --------------------------------------------------- الجنش (mm)
    def hook_90(self, dia: float) -> float:
        self._use(REF_ECP_HOOK if self.code == "ECP" else REF_ACI_HOOK)
        return (ECP_HOOK_90 if self.code == "ECP" else ACI_HOOK_90) * dia

    def stirrup_hook(self, dia: float) -> float:
        if self.code == "ECP":
            self._use(REF_ECP_STIRRUP)
            return max(ECP_STIRRUP_HOOK * dia, ECP_STIRRUP_HOOK_MIN)
        self._use(REF_ACI_STIRRUP)
        return max(ACI_STIRRUP_HOOK * dia, ACI_STIRRUP_HOOK_MIN)


# ------------------------------------------------------------ كابلات الشد اللاحق (Strands)
# خواص المنتج حسب ASTM A416 (7 أسلاك، Grade 270). الأرقام دي مش من كود التصميم،
# ولازم تتطابق مع شهادة المورد.
STRANDS = {
    "12.7": {"area": 98.7, "mass": 0.775},    # mm² ، kg/m
    "15.2": {"area": 140.0, "mass": 1.102},
}
REF_STRAND = Ref("ASTM A416 Grade 270: Ø12.7 مم = 98.7 مم² و 0.775 كجم/م، Ø15.2 مم = 140 مم² و 1.102 كجم/م",
                 "ASTM A416", False, "راجع الوزن على شهادة المورد")

# قواعد المكتب لحصر البوست تنشن المترابط (مش من الكود؛ من ملف قواعد المكتب ومن حصر مول الغردقة)
PT_OFFICE = {
    "duct_piece": 5.0,                         # م: طول قطعة الدكت؛ الوصلات = تقريب لأعلى(L/5) − 1 لكل كابل
    "grout_rate": {4: 0.00089, 5: 0.00105},    # م³/م: ≤4 أسلاك، 5 أسلاك فأكتر
}
REF_PT_OFFICE = Ref("قواعد المكتب: قطعة الدكت 5 م، جراوت 0.00089 م³/م (≤4 أسلاك) و 0.00105 م³/م (5 أسلاك)",
                    "قواعد المكتب", False, "معدلات تقريبية؛ راجعها مع المورد")


# ------------------------------------------------------------ اشتراطات تفاصيل تسليح البلاطات (مراجع الرسومات)
TOP_BAR_DEPTH = 300.0     # مم: ψt (ACI 25.4.2.5) و η (ECP 4-2-5-1) للأسياخ اللي تحتها أكتر من كده خرسانة
# ECP: نص الباب السادس في الـ OCR مشوه، فكل القيم دي محتاجة مراجعة على نسخة سليمة من الكود.
DETAIL_ECP = {"rho_min": 0.0015, "dia_min": 8.0, "s_max_main": 200.0, "s_max_dist": 250.0, "cover_min": 20.0}
REF_DET_ECP_RHO = Ref("بند 4-2-1-2-ح: أقل تسليح للصلب عالي المقاومة 0.15% من مساحة الخرسانة", ECP, False,
                      "النسبة مشوهة في الـ OCR")
REF_DET_ECP_DIA = Ref("الباب 6 (البلاطات المصمتة): أصغر قطر للأسياخ الرئيسية 8 مم", ECP, False, "الرقم مشوه في الـ OCR")
REF_DET_ECP_S = Ref("الباب 6 (البلاطات المصمتة): أقصى مسافة للأسياخ الرئيسية 200 مم (5 أسياخ في المتر)", ECP, False,
                    "الرقم مشوه في الـ OCR")
REF_DET_ECP_SD = Ref("الباب 6 (البلاطات المصمتة): أقل عدد لأسياخ التوزيع 4 في المتر", ECP, False,
                     "النص واضح، ورقم البند مشوه")
REF_DET_ECP_COVER = Ref("بند 4-?-? جدول (4-11): أقل غطاء للبلاطات 20 مم (بيئة غير معرضة)", ECP, False,
                        "الجدول مشوه في الـ OCR")
DETAIL_ACI = {"rho_min": 0.0018, "s_max_h": 2.0, "s_max_abs": 450.0, "s_max_pt_top": 300.0, "cover_min": 20.0}
REF_DET_ACI_RHO = Ref("8.6.1.1: As,min = 0.0018 Ag (بلاطات غير مسبقة الإجهاد)", ACI)
REF_DET_ACI_S = Ref("8.7.2.2: أقصى مسافة = أقل من 2h و 450 مم في القطاعات الحرجة", ACI)
REF_DET_ACI_S_PT = Ref("8.7.5.3(c): أقصى مسافة للحديد العلوي المترابط فوق الأعمدة 300 مم", ACI)
REF_DET_ACI_COVER = Ref("Table 20.5.1.3.1: أقل غطاء للبلاطات غير المعرضة 20 مم (No.11 وأصغر)", ACI, False,
                        "الجدول صورة في المرجع؛ القيمة من المعرفة العامة")


# ------------------------------------------------------------ قواعد المكتب لحصر كمرات الحافة (لوحة S-MA1-13)
BEAM_OFFICE = {
    "top_extent": 0.3,        # الحديد العلوي بيمتد 0.3 Ln جوه كل بحر (ملاحظة 3 في اللوحة)
    "end_anchor": 0.5,        # م: تثبيت الحديد العلوي عند الركيزة الطرفية (تقديري)
    "bottom_bend": 0.3,       # م: ثنية طرف الحديد السفلي (تقديري)
    "stirrup_end_zone": 0.25, # الكانات بمسافة الجدول على L/4 من كل طرف (ملاحظة 4)
    "stirrup_mid": 200.0,     # مم: مسافة الكانات في نص البحر (ملاحظة 4)
}
REF_BEAM_OFFICE = Ref("قواعد المكتب لكمرات الحافة: علوي 0.3Ln + تثبيت طرفي 0.5 م، سفلي مستمر بثنية 0.3 م، "
                      "كانات بمسافة الجدول على L/4 و @200 في النص", "قواعد المكتب", False,
                      "التثبيت والثنية تقديري؛ راجعهم مع التصميم")
