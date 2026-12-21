"""体检与检验指标归并、数值与参考范围解析及状态判定。"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class IndicatorSpec:
    """标准指标定义。"""

    canonical_name: str
    code: str
    category: str
    aliases: tuple[str, ...]


CATEGORIES: tuple[str, ...] = (
    "体格检查",
    "血常规",
    "肝功能",
    "肾功能",
    "血脂",
    "血糖",
    "甲状腺",
    "尿常规",
    "肿瘤标志物",
    "心血管",
    "电解质",
    "影像检查",
    "其他",
)

# 60+ 常见中文体检/化验指标标准映射，用于跨医院同义名称归并。
_INDICATOR_SPECS: tuple[IndicatorSpec, ...] = (
    # 体格检查
    IndicatorSpec("身高", "HEIGHT", "体格检查", ("身高",)),
    IndicatorSpec("体重", "WEIGHT", "体格检查", ("体重",)),
    IndicatorSpec(
        "体重指数 (BMI)", "BMI", "体格检查", ("体重指数", "体质指数", "身体质量指数", "BMI")
    ),
    IndicatorSpec("腰围", "WC", "体格检查", ("腰围",)),
    IndicatorSpec("收缩压 (SBP)", "SBP", "体格检查", ("收缩压", "高压", "SBP")),
    IndicatorSpec("舒张压 (DBP)", "DBP", "体格检查", ("舒张压", "低压", "DBP")),
    IndicatorSpec("心率 (HR)", "HR", "体格检查", ("心率", "脉搏", "静息心率", "HR")),
    IndicatorSpec("体温", "TEMP", "体格检查", ("体温",)),
    # 血常规
    IndicatorSpec(
        "白细胞计数 (WBC)", "WBC", "血常规", ("白细胞计数", "白细胞", "白细胞总数", "WBC")
    ),
    IndicatorSpec(
        "红细胞计数 (RBC)", "RBC", "血常规", ("红细胞计数", "红细胞", "红细胞总数", "RBC")
    ),
    IndicatorSpec(
        "血红蛋白 (HGB)", "HGB", "血常规", ("血红蛋白", "血红蛋白浓度", "血色素", "HGB", "HB")
    ),
    IndicatorSpec("红细胞压积 (HCT)", "HCT", "血常规", ("红细胞压积", "红细胞比容", "HCT")),
    IndicatorSpec("平均红细胞体积 (MCV)", "MCV", "血常规", ("平均红细胞体积", "MCV")),
    IndicatorSpec(
        "平均红细胞血红蛋白含量 (MCH)", "MCH", "血常规", ("平均红细胞血红蛋白含量", "MCH")
    ),
    IndicatorSpec(
        "平均红细胞血红蛋白浓度 (MCHC)", "MCHC", "血常规", ("平均红细胞血红蛋白浓度", "MCHC")
    ),
    IndicatorSpec(
        "血小板计数 (PLT)", "PLT", "血常规", ("血小板计数", "血小板", "血小板总数", "PLT")
    ),
    IndicatorSpec(
        "中性粒细胞百分比 (NEUT%)",
        "NEUT%",
        "血常规",
        ("中性粒细胞百分比", "中性粒细胞比率", "中性粒细胞%", "NEUT%", "GRAN%"),
    ),
    IndicatorSpec(
        "中性粒细胞绝对值 (NEUT#)",
        "NEUT#",
        "血常规",
        ("中性粒细胞绝对值", "中性粒细胞计数", "NEUT#", "ANC"),
    ),
    IndicatorSpec(
        "淋巴细胞百分比 (LYMPH%)",
        "LYMPH%",
        "血常规",
        ("淋巴细胞百分比", "淋巴细胞比率", "淋巴细胞%", "LYMPH%", "LYM%"),
    ),
    IndicatorSpec(
        "淋巴细胞绝对值 (LYMPH#)",
        "LYMPH#",
        "血常规",
        ("淋巴细胞绝对值", "淋巴细胞计数", "LYMPH#", "LYM#"),
    ),
    IndicatorSpec(
        "单核细胞百分比 (MONO%)", "MONO%", "血常规", ("单核细胞百分比", "单核细胞比率", "MONO%")
    ),
    IndicatorSpec(
        "嗜酸性粒细胞百分比 (EOS%)",
        "EOS%",
        "血常规",
        ("嗜酸性粒细胞百分比", "嗜酸性粒细胞比率", "EOS%"),
    ),
    IndicatorSpec("红细胞分布宽度 (RDW)", "RDW", "血常规", ("红细胞分布宽度", "RDW", "RDW-CV")),
    IndicatorSpec(
        "超敏C反应蛋白 (hs-CRP)",
        "hs-CRP",
        "血常规",
        ("超敏C反应蛋白", "高敏C反应蛋白", "hs-CRP", "hsCRP"),
    ),
    IndicatorSpec("C反应蛋白 (CRP)", "CRP", "血常规", ("C反应蛋白", "CRP")),
    # 肝功能
    IndicatorSpec(
        "丙氨酸氨基转移酶 (ALT)", "ALT", "肝功能", ("丙氨酸氨基转移酶", "谷丙转氨酶", "ALT", "GPT")
    ),
    IndicatorSpec(
        "天门冬氨酸氨基转移酶 (AST)",
        "AST",
        "肝功能",
        ("天门冬氨酸氨基转移酶", "门冬氨酸氨基转移酶", "谷草转氨酶", "AST", "GOT"),
    ),
    IndicatorSpec(
        "谷氨酰转肽酶 (GGT)",
        "GGT",
        "肝功能",
        ("谷氨酰转肽酶", "γ-谷氨酰转移酶", "γ-谷氨酰转肽酶", "GGT", "r-GT", "γ-GT"),
    ),
    IndicatorSpec("碱性磷酸酶 (ALP)", "ALP", "肝功能", ("碱性磷酸酶", "ALP", "AKP")),
    IndicatorSpec("总胆红素 (TBIL)", "TBIL", "肝功能", ("总胆红素", "TBIL", "TB")),
    IndicatorSpec(
        "直接胆红素 (DBIL)", "DBIL", "肝功能", ("直接胆红素", "结合胆红素", "DBIL", "DB")
    ),
    IndicatorSpec(
        "间接胆红素 (IBIL)", "IBIL", "肝功能", ("间接胆红素", "非结合胆红素", "IBIL", "IB")
    ),
    IndicatorSpec("总蛋白 (TP)", "TP", "肝功能", ("总蛋白", "血清总蛋白", "TP")),
    IndicatorSpec("白蛋白 (ALB)", "ALB", "肝功能", ("白蛋白", "血清白蛋白", "ALB")),
    IndicatorSpec("球蛋白 (GLB)", "GLB", "肝功能", ("球蛋白", "GLB")),
    IndicatorSpec("白球比 (A/G)", "A/G", "肝功能", ("白球比", "白蛋白/球蛋白", "A/G")),
    # 肾功能
    IndicatorSpec("尿素氮 (BUN)", "BUN", "肾功能", ("尿素氮", "血清尿素", "尿素", "BUN", "UREA")),
    IndicatorSpec("肌酐 (Cr)", "Cr", "肾功能", ("肌酐", "血肌酐", "血清肌酐", "CR", "CREA", "CRE")),
    IndicatorSpec("尿酸 (UA)", "UA", "肾功能", ("尿酸", "血尿酸", "血清尿酸", "UA")),
    IndicatorSpec(
        "估算肾小球滤过率 (eGFR)",
        "eGFR",
        "肾功能",
        ("估算肾小球滤过率", "肾小球滤过率", "eGFR", "GFR"),
    ),
    IndicatorSpec("胱抑素C (CysC)", "CysC", "肾功能", ("胱抑素C", "血清胱抑素C", "CysC", "Cys-C")),
    # 血脂
    IndicatorSpec("总胆固醇 (TC)", "TC", "血脂", ("总胆固醇", "血清总胆固醇", "TC", "CHOL")),
    IndicatorSpec("甘油三酯 (TG)", "TG", "血脂", ("甘油三酯", "血清甘油三酯", "TG")),
    IndicatorSpec(
        "高密度脂蛋白胆固醇 (HDL-C)",
        "HDL-C",
        "血脂",
        ("高密度脂蛋白胆固醇", "高密度脂蛋白", "HDL-C", "HDL"),
    ),
    IndicatorSpec(
        "低密度脂蛋白胆固醇 (LDL-C)",
        "LDL-C",
        "血脂",
        ("低密度脂蛋白胆固醇", "低密度脂蛋白", "LDL-C", "LDL"),
    ),
    IndicatorSpec(
        "载脂蛋白A1 (ApoA1)", "ApoA1", "血脂", ("载脂蛋白A1", "载脂蛋白AI", "ApoA1", "ApoAI")
    ),
    IndicatorSpec("载脂蛋白B (ApoB)", "ApoB", "血脂", ("载脂蛋白B", "ApoB")),
    IndicatorSpec("脂蛋白(a) (Lp(a))", "Lp(a)", "血脂", ("脂蛋白a", "脂蛋白(a)", "Lp(a)")),
    # 血糖
    IndicatorSpec(
        "空腹血糖 (GLU)", "GLU", "血糖", ("空腹血糖", "血糖", "葡萄糖", "空腹葡萄糖", "GLU", "FBG")
    ),
    IndicatorSpec("糖化血红蛋白 (HbA1c)", "HbA1c", "血糖", ("糖化血红蛋白", "HbA1c", "GHb")),
    IndicatorSpec(
        "餐后2小时血糖 (2hPG)", "2hPG", "血糖", ("餐后2小时血糖", "餐后血糖", "2hPG", "PBG")
    ),
    IndicatorSpec("空腹胰岛素 (FINS)", "FINS", "血糖", ("空腹胰岛素", "胰岛素", "FINS", "INS")),
    # 甲状腺
    IndicatorSpec("促甲状腺激素 (TSH)", "TSH", "甲状腺", ("促甲状腺激素", "促甲状腺素", "TSH")),
    IndicatorSpec(
        "游离三碘甲状腺原氨酸 (FT3)", "FT3", "甲状腺", ("游离三碘甲状腺原氨酸", "游离T3", "FT3")
    ),
    IndicatorSpec("游离甲状腺素 (FT4)", "FT4", "甲状腺", ("游离甲状腺素", "游离T4", "FT4")),
    IndicatorSpec(
        "总三碘甲状腺原氨酸 (TT3)",
        "TT3",
        "甲状腺",
        ("总三碘甲状腺原氨酸", "三碘甲状腺原氨酸", "总T3", "TT3", "T3"),
    ),
    IndicatorSpec(
        "总甲状腺素 (TT4)", "TT4", "甲状腺", ("总甲状腺素", "甲状腺素", "总T4", "TT4", "T4")
    ),
    IndicatorSpec(
        "甲状腺过氧化物酶抗体 (TPOAb)", "TPOAb", "甲状腺", ("甲状腺过氧化物酶抗体", "TPOAb", "TPO")
    ),
    # 肿瘤标志物
    IndicatorSpec("甲胎蛋白 (AFP)", "AFP", "肿瘤标志物", ("甲胎蛋白", "AFP")),
    IndicatorSpec("癌胚抗原 (CEA)", "CEA", "肿瘤标志物", ("癌胚抗原", "CEA")),
    IndicatorSpec("糖类抗原125 (CA125)", "CA125", "肿瘤标志物", ("糖类抗原125", "CA125", "CA-125")),
    IndicatorSpec(
        "糖类抗原153 (CA15-3)",
        "CA15-3",
        "肿瘤标志物",
        ("糖类抗原153", "糖类抗原15-3", "CA153", "CA15-3"),
    ),
    IndicatorSpec(
        "糖类抗原199 (CA19-9)",
        "CA19-9",
        "肿瘤标志物",
        ("糖类抗原199", "糖类抗原19-9", "CA199", "CA19-9"),
    ),
    IndicatorSpec(
        "总前列腺特异性抗原 (tPSA)",
        "tPSA",
        "肿瘤标志物",
        ("总前列腺特异性抗原", "前列腺特异性抗原", "tPSA", "PSA"),
    ),
    # 尿常规
    IndicatorSpec("尿蛋白 (PRO)", "PRO", "尿常规", ("尿蛋白", "尿液蛋白质", "PRO")),
    IndicatorSpec("尿潜血 (BLD)", "BLD", "尿常规", ("尿潜血", "尿隐血", "BLD", "ERY")),
    IndicatorSpec("尿葡萄糖 (UGLU)", "UGLU", "尿常规", ("尿葡萄糖", "尿糖", "UGLU")),
    IndicatorSpec("尿白细胞 (LEU)", "LEU", "尿常规", ("尿白细胞", "LEU")),
    IndicatorSpec("尿比重 (SG)", "SG", "尿常规", ("尿比重", "SG")),
    IndicatorSpec("尿酸碱度 (pH)", "pH", "尿常规", ("尿酸碱度", "尿pH", "尿液pH")),
    # 心血管与电解质
    IndicatorSpec("同型半胱氨酸 (HCY)", "HCY", "心血管", ("同型半胱氨酸", "HCY")),
    IndicatorSpec("血钾 (K)", "K", "电解质", ("血钾", "血清钾", "钾")),
    IndicatorSpec("血钠 (Na)", "Na", "电解质", ("血钠", "血清钠", "钠")),
    IndicatorSpec("血钙 (Ca)", "Ca", "电解质", ("血钙", "血清钙", "总钙")),
    IndicatorSpec("血磷 (P)", "P", "电解质", ("血磷", "血清磷", "无机磷")),
)


def _compact_key(text: str) -> str:
    """规范化别名键：去空白、统一括号并小写。"""
    cleaned = text.strip().replace("（", "(").replace("）", ")").replace(" ", "")
    return cleaned.lower()


def _strip_parenthetical_code(text: str) -> str:
    """剥离类似 '丙氨酸氨基转移酶(ALT)' 中的括号英文后缀。"""
    normalized = text.strip().replace("（", "(").replace("）", ")")
    return re.sub(r"\s*\([A-Za-z0-9#%/\-γr]+\)\s*$", "", normalized).strip()


# 映射表：规范化后的别名/缩写 -> IndicatorSpec（供外部和测试检查条目数量）
INDICATOR_ALIASES: dict[str, IndicatorSpec] = {}
for _spec in _INDICATOR_SPECS:
    INDICATOR_ALIASES[_compact_key(_spec.canonical_name)] = _spec
    INDICATOR_ALIASES[_compact_key(_spec.code)] = _spec
    for _alias in _spec.aliases:
        INDICATOR_ALIASES[_compact_key(_alias)] = _spec

_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("甲状腺", ("甲状腺", "tsh", "ft3", "ft4", "tpo")),
    ("血常规", ("白细胞", "红细胞", "血红蛋白", "血小板", "中性粒", "淋巴细胞", "crp")),
    ("肝功能", ("转氨酶", "胆红素", "白蛋白", "球蛋白", "磷酸酶", "肝")),
    ("肾功能", ("肌酐", "尿素", "尿酸", "肾小球", "胱抑素")),
    ("血脂", ("胆固醇", "甘油三酯", "脂蛋白", "血脂")),
    ("血糖", ("血糖", "葡萄糖", "糖化", "胰岛素")),
    ("尿常规", ("尿蛋白", "尿潜血", "尿隐血", "尿糖", "尿比重", "尿酸碱", "尿常规")),
    ("肿瘤标志物", ("甲胎蛋白", "癌胚抗原", "糖类抗原", "psa", "afp", "cea")),
    ("影像检查", ("b超", "超声", "ct", "mri", "核磁", "x光", "胸片", "dr")),
    ("心血管", ("心电图", "同型半胱氨酸", "肌钙蛋白", "bnp", "颈动脉")),
    ("电解质", ("血钾", "血钠", "血钙", "血氯", "血磷", "血镁")),
    ("体格检查", ("身高", "体重", "bmi", "腰围", "血压", "收缩压", "舒张压", "心率", "视力")),
)


def infer_category(name: str, code: str | None = None) -> str:
    """当指标未命中别名表时，根据关键词推断所属检查大类。"""
    combined = f"{name} {code or ''}".lower()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return category
    return "其他"


def normalize_indicator_name(
    name: str,
    code: str | None = None,
) -> tuple[str, str | None, str]:
    """将指标名称/缩写归并为 (canonical_name, normalized_code, category)。"""
    cleaned_name = name.strip()
    cleaned_code = code.strip() if code and code.strip() else None

    candidates: list[str] = []
    if cleaned_name:
        candidates.append(_compact_key(cleaned_name))
        stripped = _strip_parenthetical_code(cleaned_name)
        if stripped and stripped != cleaned_name:
            candidates.append(_compact_key(stripped))
    if cleaned_code:
        candidates.append(_compact_key(cleaned_code))

    for key in candidates:
        spec = INDICATOR_ALIASES.get(key)
        if spec is not None:
            return spec.canonical_name, spec.code, spec.category

    fallback_name = cleaned_name or cleaned_code or "未命名指标"
    return fallback_name, cleaned_code, infer_category(fallback_name, cleaned_code)


_INEQUALITY_PREFIX = re.compile(r"^[<>≤≥]")
_NUMERIC_LEADING = re.compile(
    r"^([+-]?\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*[a-zA-Z%μµ/°·\u4e00-\u9fff()\-↑↓*]*)$"
)
_NON_SCALAR_VALUE = re.compile(r"(?:\d\s*/\s*\d|[×xX]\s*10\s*\^)")


def parse_numeric_value(value_text: str | None) -> float | None:
    """从展示文本提取数值；不等号、血压斜杠值、科学计数法和定性描述返回 None。"""
    if not value_text:
        return None
    text = value_text.strip()
    if not text or _INEQUALITY_PREFIX.match(text) or _NON_SCALAR_VALUE.search(text):
        return None
    match = _NUMERIC_LEADING.match(text)
    if not match:
        return None
    raw_num = match.group(1).replace(",", "")
    try:
        return float(raw_num)
    except ValueError:
        return None


_NUM_TOKEN = r"([+-]?\d+(?:,\d{3})*(?:\.\d+)?)"
_RANGE_SEP = re.compile(
    rf"^\s*{_NUM_TOKEN}\s*(?:[~～—–至]|(?<=[\d])\s*-\s*(?=[+-]?\d))\s*{_NUM_TOKEN}"
)
_UPPER_ONLY = re.compile(rf"^\s*(?:<=|≤|<)\s*{_NUM_TOKEN}")
_LOWER_ONLY = re.compile(rf"^\s*(?:>=|≥|>)\s*{_NUM_TOKEN}")


def parse_reference_range(ref_range: str | None) -> tuple[float | None, float | None]:
    """解析参考范围字符串为 (ref_low, ref_high)。"""
    if not ref_range:
        return None, None
    text = ref_range.strip()
    if not text:
        return None, None

    range_match = _RANGE_SEP.match(text)
    if range_match:
        low = float(range_match.group(1).replace(",", ""))
        high = float(range_match.group(2).replace(",", ""))
        if low <= high:
            return low, high
        return high, low

    upper_match = _UPPER_ONLY.match(text)
    if upper_match:
        return None, float(upper_match.group(1).replace(",", ""))

    lower_match = _LOWER_ONLY.match(text)
    if lower_match:
        return float(lower_match.group(1).replace(",", "")), None

    return None, None


_VALID_STATUSES = frozenset({"normal", "high", "low", "abnormal"})
_HIGH_TOKENS = ("↑", "偏高", "升高", "增高", "高于")
_LOW_TOKENS = ("↓", "偏低", "降低", "减低", "低于")
_NORMAL_TOKENS = ("阴性", "未见异常", "正常", "negative", "neg", "(-)")
_ABNORMAL_TOKENS = (
    "阳性",
    "弱阳性",
    "异常",
    "脂肪肝",
    "结节",
    "囊肿",
    "息肉",
    "增生",
    "钙化",
    "斑块",
    "阳性(+)",
    "positive",
    "pos",
)


def evaluate_indicator_status(
    value_num: float | None,
    value_text: str,
    ref_low: float | None,
    ref_high: float | None,
    explicit_status: str | None = None,
) -> str:
    """结合数值与参考上下限、定性词及显式状态判定指标状态。"""
    if value_num is not None and (ref_low is not None or ref_high is not None):
        if ref_low is not None and value_num < ref_low:
            return "low"
        if ref_high is not None and value_num > ref_high:
            return "high"
        return "normal"

    normalized_text = (value_text or "").strip().lower()
    if any(tok in normalized_text for tok in _HIGH_TOKENS):
        return "high"
    if any(tok in normalized_text for tok in _LOW_TOKENS):
        return "low"

    if explicit_status and explicit_status.strip().lower() in _VALID_STATUSES:
        return explicit_status.strip().lower()

    if any(tok in normalized_text for tok in _NORMAL_TOKENS):
        return "normal"
    if any(tok in normalized_text for tok in _ABNORMAL_TOKENS) or "+" in normalized_text:
        return "abnormal"

    return "normal"
