"""体检与检验指标归并、复合项拆分、单位换算、参考范围解析及状态判定。"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from family_doctor.services.indicator_catalog import (
    _CATEGORY_EXACT_MAP,
    _CATEGORY_RULES,
    _INDICATOR_SPECS,
    CATEGORIES,
    CURRENCY_UNITS,
    INVOICE_CATEGORIES,
    PAIRED_GROUP_BY_CODE,
    PAIRED_INDICATOR_GROUPS,
    SPECIFIC_UNIT_EQUIVALENTS,
    SPECS_BY_CANONICAL_CODE,
    UNIT_CONVERSIONS,
    VISION_LOG_TO_DECIMAL,
    IndicatorSpec,
    PairedIndicatorGroup,
    ValueType,
)

__all__ = [
    "CATEGORIES",
    "CURRENCY_UNITS",
    "INDICATOR_ALIASES",
    "INVOICE_CATEGORIES",
    "PAIRED_GROUP_BY_CODE",
    "PAIRED_INDICATOR_GROUPS",
    "SPECS_BY_CANONICAL_CODE",
    "IndicatorSpec",
    "NormalizedIndicator",
    "PairedIndicatorGroup",
    "build_indicator_dedupe_key",
    "evaluate_indicator_status",
    "expand_and_normalize_indicator",
    "infer_category",
    "is_acute_visit_sign",
    "is_invoice_like_indicator",
    "normalize_category",
    "normalize_indicator_name",
    "normalize_unit",
    "parse_numeric_value",
    "parse_reference_range",
]

_METHOD_SUFFIX_RE = re.compile(
    r"\s*\((?:电发光|化学发光|发光法(?:[-－—]定量)?|定量|半定量|定性|酶法|计算值|比色法|干化学|免疫比浊|速率法|电极法|散射比浊|荧光法|胶体金|磁微粒|elisa|clia)\)\s*$",
    re.IGNORECASE,
)
_TRAILING_CODE_PAREN_RE = re.compile(r"\s*\([A-Za-z0-9#%/\-γr·.]+\)\s*$")
_PRESERVED_PAREN_WORDS = frozenset(
    {
        "左",
        "右",
        "左眼",
        "右眼",
        "裸",
        "裸眼",
        "矫正",
        "hpf",
        "lpf",
        "镜检",
        "尿",
        "超声",
        "外科触诊",
        "os",
        "od",
        "blood",
        "血粘度",
        "血流变",
        "内科",
        "心电图",
    }
)
_CJK_ASCII_SPACE_RE = re.compile(
    r"(?<=[\u4e00-\u9fff])\s+(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])\s+(?=[\u4e00-\u9fff])"
)
_CJK_CJK_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])")
_EXAM_SUMMARY_RE = re.compile(r"^(?:外科|内科)(?:\([^)]*\))?(?:查体|检查)")
_QUALITATIVE_URINE_TOKENS = frozenset(
    {
        "neg",
        "negative",
        "norm",
        "normal",
        "阴性",
        "阴性(-)",
        "(-)",
        "-",
        "正常",
        "阳性",
        "弱阳性",
        "微量",
        "trace",
        "tr",
        "+",
        "++",
        "+++",
        "++++",
        "±",
        "+-",
        "-+",
        "1+",
        "2+",
        "3+",
        "4+",
    }
)
_BLOOD_CONCENTRATION_UNIT_RE = re.compile(
    r"(?:mmol|mg|ug|μg|ng|pg|umol|μmol|u/l|iu/l|10\^|g/l|g/dl)", re.IGNORECASE
)
_HPF_OR_LPF_UNIT_RE = re.compile(r"(?:/hp|/lp|cell/hp|cast/lp|个/hp|个/lp)", re.IGNORECASE)

_BP_NAME_RE = re.compile(
    r"^(?:血压|收缩压\s*/\s*舒张压|舒张压\s*/\s*收缩压|bp)(?:\s*\([左右]臂?\)|\s*[左右])?$",
    re.IGNORECASE,
)
_BP_VALUE_RE = re.compile(
    r"^\s*(\d{2,3}(?:\.\d+)?)\s*/\s*(\d{2,3}(?:\.\d+)?)(?:\s*mmhg)?\s*$", re.IGNORECASE
)
_BP_REF_RE = re.compile(
    r"^\s*(\d{2,3}(?:\.\d+)?\s*(?:--?|—|–|~|～|至)\s*\d{2,3}(?:\.\d+)?|[<>≤≥＜＞]\s*\d{2,3}(?:\.\d+)?)\s*/\s*"
    r"(\d{2,3}(?:\.\d+)?\s*(?:--?|—|–|~|～|至)\s*\d{2,3}(?:\.\d+)?|[<>≤≥＜＞]\s*\d{2,3}(?:\.\d+)?)\s*$"
)
_VISION_NAME_RE = re.compile(r"(?:视力|裸视|bcva)", re.IGNORECASE)
_VISION_DUAL_VAL_RE = re.compile(r"^\s*(\d(?:\.\d+)?)\s*/\s*(\d(?:\.\d+)?)\s*$")
_VISION_COMPOSITE_VAL_RE = re.compile(
    r"(?:左(?:眼)?\s*[:：]?\s*(\d(?:\.\d+)?(?:/\d(?:\.\d+)?)?))\D+(?:右(?:眼)?\s*[:：]?\s*(\d(?:\.\d+)?(?:/\d(?:\.\d+)?)?))"
    r"|(?:右(?:眼)?\s*[:：]?\s*(\d(?:\.\d+)?(?:/\d(?:\.\d+)?)?))\D+(?:左(?:眼)?\s*[:：]?\s*(\d(?:\.\d+)?(?:/\d(?:\.\d+)?)?))"
)

_GLOBAL_UNIT_MAP: dict[str, str] = {
    "μmol/l": "μmol/L",
    "umol/l": "μmol/L",
    "μmoi/l": "μmol/L",
    "umoi/l": "μmol/L",
    "mmol/l": "mmol/L",
    "mg/dl": "mg/dL",
    "g/dl": "g/dL",
    "g/l": "g/L",
    "mg/l": "mg/L",
    "ug/l": "μg/L",
    "μg/l": "μg/L",
    "ng/ml": "ng/mL",
    "pg/ml": "pg/mL",
    "pmol/l": "pmol/L",
    "nmol/l": "nmol/L",
    "u/l": "U/L",
    "iu/l": "IU/L",
    "u/ml": "U/mL",
    "iu/ml": "IU/mL",
    "miu/l": "mIU/L",
    "μiu/ml": "μIU/mL",
    "uiu/ml": "μIU/mL",
    "*10^9/l": "10^9/L",
    "×10^9/l": "10^9/L",
    "x10^9/l": "10^9/L",
    "10^9/l": "10^9/L",
    "10e9/l": "10^9/L",
    "*10^12/l": "10^12/L",
    "×10^12/l": "10^12/L",
    "x10^12/l": "10^12/L",
    "10^12/l": "10^12/L",
    "10e12/l": "10^12/L",
    "kg": "kg",
    "cm": "cm",
    "kg/m²": "kg/m²",
    "kg/㎡": "kg/m²",
    "kg/m2": "kg/m²",
    "fl": "fL",
    "pg": "pg",
    "%": "%",
    "l/l": "L/L",
    "mmhg": "mmHg",
    "bpm": "bpm",
    "次/分": "bpm",
    "次/分钟": "bpm",
    "ms": "ms",
    "s": "s",
    "秒": "s",
    "mv": "mV",
    "mm/h": "mm/h",
    "mpa.s": "mPa·s",
    "mpa·s": "mPa·s",
    "个/hp": "/HP",
    "cell/hp": "/HP",
    "/hp": "/HP",
    "个/lp": "/LP",
    "cast/lp": "/LP",
    "/lp": "/LP",
    "μm": "μm",
    "um": "μm",
    "mm": "mm",
    "°": "°",
    "d": "D",
    "℃": "℃",
    "元": "元",
}


def _compact_key(text: str) -> str:
    """规范化别名键：统一全半角括号、去空白并小写。"""
    cleaned = (
        text.strip()
        .replace("（", "(")
        .replace("）", ")")
        .replace("　", "")
        .replace(" ", "")
        .replace("－", "-")
        .replace("—", "-")
    )
    return cleaned.lower()


def _strip_parenthetical_code(text: str) -> str:
    """剥离类似 '丙氨酸氨基转移酶(ALT)' 中的括号英文后缀（保留方位/镜检/尿等限定词）。"""
    normalized = text.strip().replace("（", "(").replace("）", ")")
    match = _TRAILING_CODE_PAREN_RE.search(normalized)
    if not match:
        return normalized
    inner = match.group(0).strip().lstrip("(").rstrip(")").strip().lower()
    if inner in _PRESERVED_PAREN_WORDS:
        return normalized
    return normalized[: match.start()].strip()


def _clean_name_for_match(name: str) -> str:
    """清洗指标名用于匹配：统一括号、去除末尾方法学括号。"""
    text = name.strip().replace("（", "(").replace("）", ")").replace("　", " ")
    text = re.sub(r"\s+", " ", text).strip()
    while True:
        next_text = _METHOD_SUFFIX_RE.sub("", text).strip()
        if next_text == text:
            break
        text = next_text
    return text


def _normalize_display_name(name: str) -> str:
    """对未命中内置本体的自由指标做轻量微规范化（统一括号、折叠多余空格）。"""
    text = name.strip().replace("（", "(").replace("）", ")").replace("　", " ")
    text = re.sub(r"\s+", " ", text).strip()
    text = _CJK_CJK_SPACE_RE.sub("", text)
    text = _CJK_ASCII_SPACE_RE.sub("", text)
    return text


# 映射表：规范化后的别名/缩写 -> IndicatorSpec（供外部和测试检查条目数量）
INDICATOR_ALIASES: dict[str, IndicatorSpec] = {}
for _spec in _INDICATOR_SPECS:
    INDICATOR_ALIASES[_compact_key(_spec.canonical_name)] = _spec
    if _spec.code:
        INDICATOR_ALIASES[_compact_key(_spec.code)] = _spec
    for _alias in _spec.aliases:
        INDICATOR_ALIASES[_compact_key(_alias)] = _spec

_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "眼科检查",
        (
            "眼压",
            "视力",
            "角膜",
            "前房",
            "眼底",
            "裂隙灯",
            "瞳孔",
            "色觉",
            "辨色",
            "晶状体",
            "杯盘比",
        ),
    ),
    (
        "血流变",
        (
            "血流变",
            "血粘度",
            "全血粘度",
            "血浆粘度",
            "聚集指数",
            "刚性指数",
            "变形指数",
            "血沉方程",
        ),
    ),
    ("凝血功能", ("凝血酶", "凝血活酶", "纤维蛋白原", "国际标准化比值", "aptt", "inr", "d-二聚体")),
    (
        "尿常规",
        (
            "尿蛋白",
            "尿潜血",
            "尿隐血",
            "尿糖",
            "尿比重",
            "尿酸碱",
            "尿胆原",
            "尿胆红素",
            "尿酮体",
            "亚硝酸盐",
            "尿液",
            "尿镜检",
            "尿白细胞",
            "尿红细胞",
            "管型",
        ),
    ),
    (
        "感染与胃肠",
        (
            "呼气试验",
            "幽门螺杆菌",
            "乙肝",
            "丙肝",
            "丙型肝炎",
            "梅毒",
            "hiv",
            "免疫缺陷",
            "胃蛋白酶原",
            "类风湿",
            "抗链",
            "便隐血",
            "便常规",
        ),
    ),
    ("甲状腺", ("甲状腺", "tsh", "ft3", "ft4", "tpo", "tt3", "tt4")),
    (
        "血常规",
        (
            "白细胞",
            "红细胞",
            "血红蛋白",
            "血小板",
            "中性粒",
            "淋巴细胞",
            "单核细胞",
            "嗜酸",
            "嗜碱",
            "crp",
            "血沉",
        ),
    ),
    (
        "肝功能",
        ("转氨酶", "氨基转移酶", "胆红素", "白蛋白", "球蛋白", "碱性磷酸酶", "胆碱酯酶", "白球比"),
    ),
    ("肾功能", ("肌酐", "尿素氮", "血清尿素", "尿酸", "肾小球", "胱抑素")),
    ("血脂", ("胆固醇", "甘油三酯", "甘油三脂", "脂蛋白", "血脂")),
    ("血糖", ("血糖", "葡萄糖", "糖化", "胰岛素")),
    (
        "肿瘤标志物",
        (
            "甲胎蛋白",
            "癌胚抗原",
            "糖类抗原",
            "糖基类抗原",
            "前列腺特异性抗原",
            "鳞癌",
            "鳞状细胞癌",
            "烯醇化酶",
            "psa",
            "afp",
            "cea",
            "nse",
            "scc",
            "cyfra",
        ),
    ),
    (
        "心肌酶与心血管",
        (
            "心电图",
            "肌酸激酶",
            "乳酸脱氢酶",
            "同型半胱氨酸",
            "肌钙蛋白",
            "bnp",
            "pr间期",
            "qt间期",
            "qrs",
            "电轴",
            "rv5",
            "sv1",
            "颈动脉内-中膜",
        ),
    ),
    (
        "影像检查",
        (
            "b超",
            "彩超",
            "超声",
            "ct",
            "mri",
            "核磁",
            "x光",
            "x线",
            "胸片",
            "dr",
            "胃镜",
            "肠镜",
            "骨密度",
            "多普勒",
            "心动图",
        ),
    ),
    (
        "电解质与生化",
        ("血钾", "血钠", "血钙", "血氯", "血磷", "血镁", "血清钾", "血清钠", "血清钙", "血清镁"),
    ),
    (
        "体格检查",
        ("身高", "体重", "bmi", "腰围", "臀围", "血压", "收缩压", "舒张压", "心率", "脉搏", "体温"),
    ),
    ("专科查体", ("查体", "触诊", "叩诊", "听诊", "心律", "心音", "肺部", "浅表淋巴结")),
)


def normalize_category(raw_category: str | None) -> str:
    """将原始检查大类映射到 18 个固定标准大类之一。"""
    if not raw_category or not raw_category.strip():
        return "其他"
    compact = _compact_key(raw_category)
    if compact in _CATEGORY_EXACT_MAP:
        return _CATEGORY_EXACT_MAP[compact]
    # 尝试去括号后再匹配精确表
    base = _strip_parenthetical_code(raw_category)
    base_compact = _compact_key(base)
    if base_compact in _CATEGORY_EXACT_MAP:
        return _CATEGORY_EXACT_MAP[base_compact]
    for category, keywords in _CATEGORY_RULES:
        if any(kw in compact for kw in keywords):
            return category
    return "其他"


def infer_category(name: str, code: str | None = None) -> str:
    """当指标未命中别名表时，根据关键词推断所属检查大类。"""
    combined = f"{name} {code or ''}".lower()
    if "呼气试验" in combined:
        return "感染与胃肠"
    if _EXAM_SUMMARY_RE.match(_clean_name_for_match(name)):
        return "专科查体"
    if any(
        tok in combined
        for tok in ("超声", "彩超", "ct", "核磁", "mri", "x光", "x线", "胃镜", "肠镜")
    ):
        return "影像检查"
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(kw in combined for kw in keywords):
            return category
    return "其他"


def normalize_unit(unit: str | None, *, canonical_code: str | None = None) -> str | None:
    """清洗单位异形（Unicode µ/μ、OCR 错别字 μmoI/L、*10^9/L、Kg 等）。"""
    if not unit or not unit.strip():
        return None
    cleaned = unit.strip().replace("µ", "μ").replace("　", "").replace(" ", "")
    key = cleaned.lower()
    if canonical_code and canonical_code in SPECIFIC_UNIT_EQUIVALENTS:
        spec_map = SPECIFIC_UNIT_EQUIVALENTS[canonical_code]
        if key in spec_map:
            return spec_map[key]
    return _GLOBAL_UNIT_MAP.get(key, unit.strip().replace("µ", "μ"))


def _is_urine_context(
    raw_category: str | None,
    raw_name: str,
    value_text: str,
    norm_unit: str | None,
    ref_range: str | None,
) -> bool:
    if norm_unit and _BLOOD_CONCENTRATION_UNIT_RE.search(norm_unit):
        return False
    cat = (raw_category or "").strip()
    cat_no_false = cat.replace("糖尿病", "").replace("尿酸", "")
    name_no_false = raw_name.replace("糖尿病", "").replace("尿酸", "")
    if "尿" in cat_no_false or "尿" in name_no_false:
        return True
    val_low = value_text.strip().lower()
    ref_low = (ref_range or "").strip().lower()
    return val_low in _QUALITATIVE_URINE_TOKENS and (
        not ref_low
        or ref_low in _QUALITATIVE_URINE_TOKENS
        or "阴性" in ref_low
        or "弱阳性" in ref_low
    )


def _match_vision_spec(cleaned_name: str) -> IndicatorSpec | None:
    """视力指标 4 槽位路由：未注明裸眼/矫正的默认归入矫正视力。"""
    if not _VISION_NAME_RE.search(cleaned_name):
        return None
    lower = cleaned_name.lower()
    is_left = "左" in cleaned_name or "os" in lower
    is_right = "右" in cleaned_name or "od" in lower
    if is_left == is_right:
        return None
    is_uncorrected = "裸" in cleaned_name
    if is_left:
        return SPECS_BY_CANONICAL_CODE[
            "VISION_UNCORRECTED_L" if is_uncorrected else "VISION_CORRECTED_L"
        ]
    return SPECS_BY_CANONICAL_CODE[
        "VISION_UNCORRECTED_R" if is_uncorrected else "VISION_CORRECTED_R"
    ]


def _resolve_spec_with_context(
    name: str,
    code: str | None = None,
    *,
    raw_category: str | None = None,
    value_text: str = "",
    unit: str | None = None,
    ref_range: str | None = None,
) -> IndicatorSpec | None:
    """基于 (raw_category/标本, 名称, 缩写, 单位, 结果形态) 上下文联合解析标准本体。"""
    raw_name = name.strip()
    if not raw_name and not code:
        return None

    # 内外科长汇总项避免被括号内列举器官字样误归入甲状腺/肝功能
    if _EXAM_SUMMARY_RE.match(_clean_name_for_match(raw_name)):
        return None

    norm_unit = normalize_unit(unit)
    norm_unit_l = (norm_unit or "").lower()
    cleaned_name = _clean_name_for_match(raw_name)
    compact = _compact_key(cleaned_name)
    compact_no_paren = _compact_key(_strip_parenthetical_code(cleaned_name))
    compact_code = _compact_key(code) if code and code.strip() else ""
    raw_cat = (raw_category or "").strip()

    # 1. 血流变上下文优先隔离（防止“压积 / 红细胞压积（血粘度）”撞血常规 HCT）
    if (
        "血流变" in raw_cat
        or "血粘度" in raw_cat
        or "血粘度" in raw_name
        or "血流变" in raw_name
        or compact == "压积"
    ) and any(tok in compact for tok in ("压积", "比容", "hct")):
        return SPECS_BY_CANONICAL_CODE["HEMO_HCT"]

    # 2. 尿镜检优先隔离（带 /HP、/LP、HPF、镜检）
    if (
        _HPF_OR_LPF_UNIT_RE.search(norm_unit_l)
        or "hpf" in compact
        or "lpf" in compact
        or "镜检" in raw_name
        or "尿镜检" in raw_cat
    ):
        if any(tok in compact for tok in ("白细胞", "wbc")):
            return SPECS_BY_CANONICAL_CODE["URINE_WBC_MICRO"]
        if any(tok in compact for tok in ("红细胞", "rbc")):
            return SPECS_BY_CANONICAL_CODE["URINE_RBC_MICRO"]
        if "上皮细胞" in compact:
            return SPECS_BY_CANONICAL_CODE["URINE_EPI_MICRO"]
        if "管型" in compact:
            return SPECS_BY_CANONICAL_CODE["URINE_CAST_MICRO"]
        if "结晶" in compact:
            return SPECS_BY_CANONICAL_CODE["URINE_CRYS_MICRO"]
        if "细菌" in compact:
            return SPECS_BY_CANONICAL_CODE["URINE_BACT_MICRO"]
        if any(tok in compact for tok in ("其它", "其他")):
            return SPECS_BY_CANONICAL_CODE["URINE_OTHER_MICRO"]

    # 3. 尿常规干化学优先隔离（彻底堵住尿糖/尿白细胞/尿红细胞/尿胆红素串台）
    urine_ctx = _is_urine_context(raw_category, raw_name, value_text, norm_unit, ref_range)
    if urine_ctx:
        if compact in ("葡萄糖", "glu", "尿糖", "尿葡萄糖", "uglu") or compact_code in (
            "glu",
            "uglu",
        ):
            return SPECS_BY_CANONICAL_CODE["URINE_GLU"]
        if compact in (
            "白细胞",
            "白细胞计数",
            "白细胞数",
            "wbc",
            "尿白细胞",
            "尿白细胞酯酶",
            "leu",
        ) or compact_code in ("wbc", "leu"):
            return SPECS_BY_CANONICAL_CODE["URINE_LEU"]
        if compact in (
            "红细胞",
            "红细胞计数",
            "红细胞数",
            "rbc",
            "尿潜血",
            "尿隐血",
            "尿红细胞",
            "bld",
            "ery",
        ) or compact_code in ("rbc", "bld", "ery"):
            return SPECS_BY_CANONICAL_CODE["URINE_BLD"]
        if compact in ("胆红素", "尿胆红素", "胆红素(尿)", "ubil") or compact_code in (
            "bil",
            "ubil",
        ):
            return SPECS_BY_CANONICAL_CODE["URINE_BIL"]
        if compact in ("酮体", "尿酮体", "酮体(尿)", "ket") or compact_code == "ket":
            return SPECS_BY_CANONICAL_CODE["URINE_KET"]
        if compact in ("亚硝酸盐", "尿亚硝酸盐", "nit") or compact_code == "nit":
            return SPECS_BY_CANONICAL_CODE["URINE_NIT"]
        if compact in ("蛋白", "蛋白质", "尿蛋白", "尿液蛋白质", "pro") or compact_code == "pro":
            return SPECS_BY_CANONICAL_CODE["URINE_PRO"]
        if compact in ("尿胆原", "uro") or compact_code == "uro":
            return SPECS_BY_CANONICAL_CODE["URINE_URO"]

    # 4. 视力 4 槽位路由
    vision_spec = _match_vision_spec(cleaned_name)
    if vision_spec is not None:
        return vision_spec

    # 5. 五分类仅写细胞名时按单位区分 % 与 #
    _diff_map = {
        "中性粒细胞": ("BLOOD_NEUT_PCT", "BLOOD_NEUT_ABS"),
        "嗜中性粒细胞": ("BLOOD_NEUT_PCT", "BLOOD_NEUT_ABS"),
        "淋巴细胞": ("BLOOD_LYMPH_PCT", "BLOOD_LYMPH_ABS"),
        "单核细胞": ("BLOOD_MONO_PCT", "BLOOD_MONO_ABS"),
        "嗜酸性粒细胞": ("BLOOD_EOS_PCT", "BLOOD_EOS_ABS"),
        "嗜酸性细胞": ("BLOOD_EOS_PCT", "BLOOD_EOS_ABS"),
        "嗜碱性粒细胞": ("BLOOD_BASO_PCT", "BLOOD_BASO_ABS"),
        "嗜碱性细胞": ("BLOOD_BASO_PCT", "BLOOD_BASO_ABS"),
    }
    if compact in _diff_map:
        pct_code, abs_code = _diff_map[compact]
        if norm_unit == "%":
            return SPECS_BY_CANONICAL_CODE[pct_code]
        if norm_unit in ("10^9/L", "G/L"):
            return SPECS_BY_CANONICAL_CODE[abs_code]

    # 6. 精确匹配标准本体别名表
    candidates: list[str] = []
    if compact:
        candidates.append(compact)
    if compact_no_paren and compact_no_paren != compact:
        candidates.append(compact_no_paren)
    raw_compact = _compact_key(raw_name)
    if raw_compact and raw_compact not in candidates:
        candidates.append(raw_compact)
    if compact_code:
        candidates.append(compact_code)

    for key in candidates:
        spec = INDICATOR_ALIASES.get(key)
        if spec is not None:
            return spec
    return None


def normalize_indicator_name(
    name: str,
    code: str | None = None,
    *,
    raw_category: str | None = None,
    value_text: str = "",
    unit: str | None = None,
    ref_range: str | None = None,
) -> tuple[str, str | None, str]:
    """将指标名称/缩写归并为 (canonical_name, normalized_code, category)。"""
    cleaned_name = name.strip()
    cleaned_code = code.strip() if code and code.strip() else None

    spec = _resolve_spec_with_context(
        cleaned_name,
        cleaned_code,
        raw_category=raw_category,
        value_text=value_text,
        unit=unit,
        ref_range=ref_range,
    )
    if spec is not None:
        return spec.canonical_name, spec.code, spec.category

    fallback_name = (
        _normalize_display_name(cleaned_name) if cleaned_name else (cleaned_code or "未命名指标")
    )
    norm_cat = normalize_category(raw_category)
    inferred_cat = infer_category(fallback_name, cleaned_code)
    resolved_cat = norm_cat if norm_cat != "其他" else inferred_cat
    return fallback_name, cleaned_code, resolved_cat


_INEQUALITY_PREFIX = re.compile(r"^[<>≤≥＜＞]")
_INEQUALITY_BOUND_RE = re.compile(r"^(<=|>=|≤|≥|<|>|＜|＞)\s*([+-]?\d+(?:,\d{3})*(?:\.\d+)?)")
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


def _parse_inequality_bound(value_text: str | None) -> tuple[str, float] | None:
    """提取检出限结果（如 '< 1'、'≥10'），仅用于状态比较。"""
    if not value_text:
        return None
    match = _INEQUALITY_BOUND_RE.match(value_text.strip())
    if not match:
        return None
    op = match.group(1).replace("＜", "<").replace("＞", ">")
    try:
        return op, float(match.group(2).replace(",", ""))
    except ValueError:
        return None


_NUM_TOKEN = r"([+-]?\d+(?:,\d{3})*(?:\.\d+)?)"
# 支持 -- / --- / — / – / ~ / ～ / 至 / 单连字符 -，防止 '125--350' 将第二个 '-' 当负号
_RANGE_SEP = re.compile(
    rf"^\s*{_NUM_TOKEN}\s*(?:[-－]{{2,}}|[~～—–至]|(?<=[\d])\s*[-－]\s*(?=[+-]?\d))\s*{_NUM_TOKEN}"
)
_UPPER_ONLY = re.compile(rf"^\s*(?:<=|≤|<)\s*{_NUM_TOKEN}")
_LOWER_ONLY = re.compile(rf"^\s*(?:>=|≥|>)\s*{_NUM_TOKEN}")
_GENDER_REF_MALE_RE = re.compile(r"男(?:性)?\s*[:：]?\s*([^女;；/]+)")
_GENDER_REF_FEMALE_RE = re.compile(r"女(?:性)?\s*[:：]?\s*([^男;；/]+)")
_TIER_NEGATIVE_RE = re.compile(
    r"阴性\s*[:：]?\s*([<>≤≥]=?\s*[+-]?\d+(?:\.\d+)?(?:\s*(?:--?|~|～|—|–|至)\s*[+-]?\d+(?:\.\d+)?)?)"
)


def _normalize_ref_symbols(text: str) -> str:
    return (
        text.strip()
        .replace("＜", "<")
        .replace("＞", ">")
        .replace("；", ";")
        .replace("：", ":")
        .replace("－", "-")
    )


def parse_reference_range(
    ref_range: str | None,
    *,
    gender: str | None = None,
) -> tuple[float | None, float | None]:
    """解析参考范围字符串为 (ref_low, ref_high)，支持 --、全角符号、男女双区间及分档串。"""
    if not ref_range:
        return None, None
    text = _normalize_ref_symbols(ref_range)
    if not text:
        return None, None

    # 1. 男女双区间（必须结合 gender 选择，否则不盲抓第一组）
    if "男" in text and "女" in text:
        if gender == "male":
            m = _GENDER_REF_MALE_RE.search(text)
            text = m.group(1).strip() if m else ""
        elif gender == "female":
            m = _GENDER_REF_FEMALE_RE.search(text)
            text = m.group(1).strip() if m else ""
        else:
            return None, None
        if not text:
            return None, None

    # 2. 分档阈值串（例如 '阴性:<0.9;阳性:>=1.0;灰区:0.9-1.0'、'阴性≤99'）
    if "阴性" in text:
        tier = _TIER_NEGATIVE_RE.search(text)
        if tier:
            text = tier.group(1).strip()

    # 3. 常规区间 / 单侧阈值
    range_match = _RANGE_SEP.match(text)
    if range_match:
        low = float(range_match.group(1).replace(",", ""))
        high = float(range_match.group(2).replace(",", ""))
        return (low, high) if low <= high else (high, low)

    upper_match = _UPPER_ONLY.match(text)
    if upper_match:
        return None, float(upper_match.group(1).replace(",", ""))

    lower_match = _LOWER_ONLY.match(text)
    if lower_match:
        return float(lower_match.group(1).replace(",", "")), None

    return None, None


_VALID_STATUSES = frozenset({"normal", "high", "low", "abnormal", "not_done"})
_NOT_DONE_SUBSTR_TOKENS = ("免做", "放弃检查", "弃检", "拒查")
_NOT_DONE_AMBIGUOUS_RE = re.compile(
    r"(?:^|[\s，,；;（(])(?:未查|未检|未做)(?!出|见|及)(?:$|[\s，,；;）)])"
)
_HIGH_TOKENS = ("↑", "偏高", "升高", "增高", "高于")
_LOW_TOKENS = ("↓", "偏低", "降低", "减低", "低于")
_NORMAL_TOKENS = ("阴性", "未见明显异常", "未见异常", "正常", "negative", "neg", "norm", "(-)")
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
    "肌瘤",
    "结石",
    "返流",
    "心动过缓",
    "心动过速",
    "t波低平",
    "st-t",
    "错构瘤",
    "动脉硬化",
    "胃炎",
    "食管炎",
)


def _is_not_done_value(value_text: str | None) -> bool:
    cleaned = (value_text or "").strip()
    if not cleaned:
        return False
    if any(tok in cleaned for tok in _NOT_DONE_SUBSTR_TOKENS):
        return True
    return bool(_NOT_DONE_AMBIGUOUS_RE.search(cleaned))


def evaluate_indicator_status(
    value_num: float | None,
    value_text: str,
    ref_low: float | None,
    ref_high: float | None,
    explicit_status: str | None = None,
    *,
    value_type: ValueType = "numeric",
) -> str:
    """结合数值与参考上下限、检出限、未检词、定性词及显式状态判定指标状态。"""
    if _is_not_done_value(value_text):
        return "not_done"

    if value_num is not None and (ref_low is not None or ref_high is not None):
        if ref_low is not None and value_num < ref_low:
            return "low"
        if ref_high is not None and value_num > ref_high:
            return "high"
        return "normal"

    ineq = _parse_inequality_bound(value_text)
    if ineq is not None and (ref_low is not None or ref_high is not None):
        op, bound = ineq
        # 先判超限（异常），再判正常区间，避免双侧区间下 '>600' vs '0-34' 或 '<5' vs '12-22' 误判为 normal
        if op in (">", ">=", "≥") and ref_high is not None and bound >= ref_high:
            return "high"
        if op in ("<", "<=", "≤") and ref_low is not None and bound <= ref_low:
            return "low"
        if op in ("<", "<=", "≤") and ref_high is not None and bound <= ref_high:
            return "normal"
        if op in (">", ">=", "≥") and ref_low is not None and bound >= ref_low:
            return "normal"

    normalized_text = (value_text or "").strip().lower()
    if value_type != "text":
        if any(tok in normalized_text for tok in _HIGH_TOKENS):
            return "high"
        if any(tok in normalized_text for tok in _LOW_TOKENS):
            return "low"

    if explicit_status and explicit_status.strip().lower() in _VALID_STATUSES:
        exp = explicit_status.strip().lower()
        # 长文本影像/查体描述不保留因“减低/增高”字眼误标的 low/high
        if value_type == "text" and exp in ("high", "low"):
            return "abnormal"
        return exp

    if normalized_text == "未见" or normalized_text in _NORMAL_TOKENS:
        return "normal"
    # 剥离否定式正常措辞（如“未见异常”、“前列腺未见异常钙化”、“双肾未见结石及积液”、“未检出钙化”）
    _neg_noun = (
        r"(?:异常|血流信号|钙化|结节|囊肿|斑块|息肉|扩张|积液|结石|肌瘤|返流|反流|"
        r"增生|硬化|占位|肿块|炎症|胃炎|食管炎|脂肪肝|错构瘤|动脉硬化)"
    )
    scan_text = re.sub(
        rf"(?:未见明显|未见|未查见明显|未查见|未检出明显|未检出|无明显|无)\s*(?:异常\s*)?{_neg_noun}(?:\s*(?:及|、|和|或)\s*(?:异常\s*)?{_neg_noun})*",
        "",
        normalized_text,
    )
    if any(tok in scan_text for tok in _ABNORMAL_TOKENS) or "+" in scan_text:
        return "abnormal"
    if any(tok in normalized_text for tok in _NORMAL_TOKENS):
        return "normal"

    return "normal"


def _format_number(val: float, decimals: int) -> str:
    if decimals <= 0:
        return f"{round(val):.0f}"
    formatted = f"{val:.{decimals}f}".rstrip("0").rstrip(".")
    return formatted if formatted else "0"


def _convert_vision_to_decimal(raw_text: str) -> tuple[float | None, str, bool]:
    """将 5 分制或 '4.8/0.6' 双制式视力统一换算为小数记录法。"""
    cleaned = raw_text.strip()
    if not cleaned or _is_not_done_value(cleaned):
        return None, cleaned, False

    dual = _VISION_DUAL_VAL_RE.match(cleaned)
    if dual:
        a, b = float(dual.group(1)), float(dual.group(2))
        dec = b if (3.0 <= a <= 5.3 and 0.01 <= b <= 2.5) else (a if 0.01 <= a <= 2.5 else b)
        return dec, _format_number(dec, 2), True

    num = parse_numeric_value(cleaned)
    if num is None:
        return None, cleaned, False
    if 3.0 <= num <= 5.3:
        rounded_key = round(num, 1)
        dec = VISION_LOG_TO_DECIMAL.get(rounded_key, round(10 ** (num - 5.0), 2))
        return dec, _format_number(dec, 2), True
    return num, _format_number(num, 2), False


def _parse_vision_ref_low(raw_ref: str | None) -> float | None:
    if not raw_ref or not raw_ref.strip():
        return None
    cleaned = raw_ref.strip()
    dual = _VISION_DUAL_VAL_RE.match(cleaned)
    if dual:
        a, b = float(dual.group(1)), float(dual.group(2))
        return b if (3.0 <= a <= 5.3 and 0.01 <= b <= 2.5) else min(a, b)
    low, high = parse_reference_range(cleaned)
    if low is not None and 3.0 <= low <= 5.3:
        return VISION_LOG_TO_DECIMAL.get(round(low, 1), round(10 ** (low - 5.0), 2))
    if low is not None:
        return low
    if high is None:
        num = parse_numeric_value(cleaned)
        if num is not None:
            if 3.0 <= num <= 5.3:
                return VISION_LOG_TO_DECIMAL.get(round(num, 1), round(10 ** (num - 5.0), 2))
            return num
    return None


def _make_source_group_id(name: str, value_text: str) -> str:
    digest = hashlib.sha1(f"{name.strip()}|{value_text.strip()}".encode()).hexdigest()[:12]
    return f"grp_{digest}"


_PRIMARY_NUM_PREFIX_RE = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?)\s*[(（@]")
_ACUTE_VISIT_SIGN_TOKENS = (
    "主诉",
    "现病史",
    "既往史",
    "个人史",
    "家族史",
    "过敏史",
    "婚育史",
    "月经史",
    "压痛",
    "叩痛",
    "叩击痛",
    "反跳痛",
    "挤压征",
    "肌紧张",
    "活动受限",
    "红肿",
    "肿胀",
    "皮疹",
    "淤血",
    "瘀斑",
    "水疱",
)


def build_indicator_dedupe_key(
    canonical_name: str,
    value_num: float | None,
    value_text: str,
    unit: str | None,
) -> tuple[str, str, str]:
    """同记录指标去重键：支持无 value_num 时从括号/@ 前抽取主数值（如 '47.50' 与 '47.50 (7.11 mm)'）。"""
    canon_k = canonical_name.strip().lower()
    unit_k = (unit or "").strip().lower()
    if value_num is not None:
        return (canon_k, f"num:{float(value_num):g}", unit_k)
    m = _PRIMARY_NUM_PREFIX_RE.match(value_text or "")
    if m:
        try:
            return (canon_k, f"num:{float(m.group(1)):g}", unit_k)
        except ValueError:
            pass
    return (canon_k, (value_text or "").strip().lower(), unit_k)


def is_acute_visit_sign(
    *,
    name: str,
    value_text: str = "",
    canonical_code: str | None = None,
    value_num: float | None = None,
) -> bool:
    """判断门诊病历条目是否为急性查体体征或病史段（目录内置项与数值测量项绝不误滤）。"""
    del value_text
    if canonical_code is not None or value_num is not None:
        return False
    compact = _compact_key(name)
    if not compact:
        return False
    return any(tok in compact for tok in _ACUTE_VISIT_SIGN_TOKENS)


def is_invoice_like_indicator(
    *,
    category: str | None,
    name: str,
    unit: str | None,
) -> bool:
    """判断单条指标是否属于发票/费用/医保结算金额条目。"""
    cat_compact = _compact_key(category or "")
    if cat_compact in {_compact_key(c) for c in INVOICE_CATEGORIES}:
        return True
    if unit and unit.strip().lower() in CURRENCY_UNITS:
        return True
    name_c = _compact_key(name)
    return any(
        kw in name_c
        for kw in (
            "医事服务费",
            "诊察费",
            "诊查费",
            "金额合计",
            "个人自付",
            "个人自费",
            "个人现金支付",
            "个人账户支付",
            "医保范围内",
            "大病保障范围内",
            "门诊大额支付",
        )
    )


def _infer_value_type(
    spec: IndicatorSpec | None,
    value_num: float | None,
    value_text: str,
) -> ValueType:
    if spec is not None:
        return spec.value_type
    if value_num is not None:
        return "numeric"
    val = value_text.strip().lower()
    if val in _QUALITATIVE_URINE_TOKENS or val in ("阴性", "阳性", "弱阳性", "正常", "未见异常"):
        return "semi_quant"
    if _is_not_done_value(value_text):
        return "numeric"
    return "text"


def _append_note(existing: str | None, addition: str) -> str:
    base = (existing or "").strip()
    if not base:
        return addition
    if addition in base:
        return base
    return f"{base}；{addition}"


@dataclass
class NormalizedIndicator:
    """规整后的单条结构化指标（同时完整保留 raw_* 原始真源）。"""

    category: str
    name: str
    canonical_name: str
    canonical_code: str | None
    code: str | None
    value_type: ValueType
    value_num: float | None
    value_text: str
    unit: str | None
    ref_low: float | None
    ref_high: float | None
    ref_range: str | None
    status: str
    notes: str | None
    raw_category: str | None
    raw_name: str
    raw_value_text: str
    raw_unit: str | None
    raw_ref_range: str | None
    source_group_id: str | None = None
    converted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "name": self.name,
            "canonical_name": self.canonical_name,
            "canonical_code": self.canonical_code,
            "code": self.code,
            "value_type": self.value_type,
            "value_num": self.value_num,
            "value_text": self.value_text,
            "unit": self.unit,
            "ref_low": self.ref_low,
            "ref_high": self.ref_high,
            "ref_range": self.ref_range,
            "status": self.status,
            "notes": self.notes,
            "raw_category": self.raw_category,
            "raw_name": self.raw_name,
            "raw_value_text": self.raw_value_text,
            "raw_unit": self.raw_unit,
            "raw_ref_range": self.raw_ref_range,
            "source_group_id": self.source_group_id,
        }


def _apply_unit_conversion_and_check(
    spec: IndicatorSpec | None,
    *,
    value_num: float | None,
    value_text: str,
    unit: str | None,
    ref_low: float | None,
    ref_high: float | None,
    ref_range: str | None,
    notes: str | None,
) -> tuple[float | None, str, str | None, float | None, float | None, str | None, str | None, bool]:
    if spec is None:
        return value_num, value_text, unit, ref_low, ref_high, ref_range, notes, False

    norm_unit = normalize_unit(unit, canonical_code=spec.canonical_code)
    if norm_unit is None:
        return value_num, value_text, None, ref_low, ref_high, ref_range, notes, False

    unit_key = norm_unit.lower()
    # 1. 检查确定性系数换算（仅当 value_num 非空时才同步换算值/单位/参考范围，避免检出限 '<10 mg/dl' 量纲失配）
    conversions = UNIT_CONVERSIONS.get(spec.canonical_code, ())
    for conv in conversions:
        if unit_key == conv.source_unit_key:
            if value_num is None:
                return value_num, value_text, norm_unit, ref_low, ref_high, ref_range, notes, False
            if conv.max_source_value is not None and value_num > conv.max_source_value:
                break
            new_num = round(value_num * conv.factor, conv.decimals)
            new_text = _format_number(new_num, conv.decimals)
            new_low = round(ref_low * conv.factor, conv.decimals) if ref_low is not None else None
            new_high = (
                round(ref_high * conv.factor, conv.decimals) if ref_high is not None else None
            )
            new_ref = ref_range
            if new_low is not None and new_high is not None:
                new_ref = f"{_format_number(new_low, conv.decimals)}-{_format_number(new_high, conv.decimals)}"
            elif new_high is not None:
                new_ref = f"≤{_format_number(new_high, conv.decimals)}"
            elif new_low is not None:
                new_ref = f"≥{_format_number(new_low, conv.decimals)}"
            return new_num, new_text, conv.target_unit, new_low, new_high, new_ref, notes, True

    # 2. 单位合理性防错位校验（如 MCH 错标 fL、MCHC 错标 pg、RDW-SD 错标 g/L）
    if spec.allowed_units:
        allowed_keys = {u.lower() for u in spec.allowed_units}
        if unit_key not in allowed_keys:
            notes = _append_note(
                notes,
                f"单位疑似原报告表格错行（原标 {unit}），请核对原报告",
            )

    return value_num, value_text, norm_unit, ref_low, ref_high, ref_range, notes, False


def _build_bp_pair(
    *,
    raw_name: str,
    raw_value_text: str,
    raw_unit: str | None,
    raw_ref_range: str | None,
    raw_category: str | None,
    notes: str | None,
    source_group_id: str | None,
) -> list[NormalizedIndicator] | None:
    cleaned_name = _clean_name_for_match(raw_name)
    if not _BP_NAME_RE.match(cleaned_name):
        return None
    val_match = _BP_VALUE_RE.match(raw_value_text.strip())
    if not val_match:
        return None
    first = float(val_match.group(1))
    second = float(val_match.group(2))
    swapped = "舒张压/收缩压" in _compact_key(cleaned_name)
    sbp_val, dbp_val = (second, first) if swapped else (first, second)
    if sbp_val <= dbp_val or sbp_val < 40 or dbp_val < 20 or sbp_val > 300 or dbp_val > 220:
        return None

    sbp_ref_str: str | None = None
    dbp_ref_str: str | None = None
    if raw_ref_range:
        rm = _BP_REF_RE.match(raw_ref_range.strip())
        if rm:
            r1, r2 = rm.group(1).strip(), rm.group(2).strip()
            sbp_ref_str, dbp_ref_str = (r2, r1) if swapped else (r1, r2)

    sbp_low, sbp_high = parse_reference_range(sbp_ref_str) if sbp_ref_str else (90.0, 140.0)
    dbp_low, dbp_high = parse_reference_range(dbp_ref_str) if dbp_ref_str else (60.0, 90.0)
    sbp_status = evaluate_indicator_status(sbp_val, _format_number(sbp_val, 0), sbp_low, sbp_high)
    dbp_status = evaluate_indicator_status(dbp_val, _format_number(dbp_val, 0), dbp_low, dbp_high)

    group_id = source_group_id or _make_source_group_id(raw_name, raw_value_text)
    origin_note = _append_note(notes, f"拆分自 {raw_name}: {raw_value_text}")

    sbp_spec = SPECS_BY_CANONICAL_CODE["BP_SBP"]
    dbp_spec = SPECS_BY_CANONICAL_CODE["BP_DBP"]
    return [
        NormalizedIndicator(
            category=sbp_spec.category,
            name="收缩压",
            canonical_name=sbp_spec.canonical_name,
            canonical_code=sbp_spec.canonical_code,
            code=sbp_spec.code,
            value_type="numeric",
            value_num=sbp_val,
            value_text=_format_number(sbp_val, 0),
            unit="mmHg",
            ref_low=sbp_low if sbp_ref_str else None,
            ref_high=sbp_high if sbp_ref_str else None,
            ref_range=sbp_ref_str,
            status=sbp_status,
            notes=origin_note,
            raw_category=raw_category,
            raw_name=raw_name,
            raw_value_text=raw_value_text,
            raw_unit=raw_unit,
            raw_ref_range=raw_ref_range,
            source_group_id=group_id,
        ),
        NormalizedIndicator(
            category=dbp_spec.category,
            name="舒张压",
            canonical_name=dbp_spec.canonical_name,
            canonical_code=dbp_spec.canonical_code,
            code=dbp_spec.code,
            value_type="numeric",
            value_num=dbp_val,
            value_text=_format_number(dbp_val, 0),
            unit="mmHg",
            ref_low=dbp_low if dbp_ref_str else None,
            ref_high=dbp_high if dbp_ref_str else None,
            ref_range=dbp_ref_str,
            status=dbp_status,
            notes=origin_note,
            raw_category=raw_category,
            raw_name=raw_name,
            raw_value_text=raw_value_text,
            raw_unit=raw_unit,
            raw_ref_range=raw_ref_range,
            source_group_id=group_id,
        ),
    ]


def _build_composite_vision_pair(
    *,
    raw_name: str,
    raw_value_text: str,
    raw_unit: str | None,
    raw_ref_range: str | None,
    raw_category: str | None,
    notes: str | None,
    source_group_id: str | None,
) -> list[NormalizedIndicator] | None:
    cleaned_name = _clean_name_for_match(raw_name)
    if not _VISION_NAME_RE.search(cleaned_name):
        return None
    if "左" in cleaned_name and "右" not in cleaned_name:
        return None
    if "右" in cleaned_name and "左" not in cleaned_name:
        return None

    left_val: str | None = None
    right_val: str | None = None
    comp = _VISION_COMPOSITE_VAL_RE.search(raw_value_text)
    if comp:
        if comp.group(1) and comp.group(2):
            left_val, right_val = comp.group(1), comp.group(2)
        elif comp.group(3) and comp.group(4):
            right_val, left_val = comp.group(3), comp.group(4)
    elif re.search(r"左\s*/\s*右", cleaned_name):
        slash = _VISION_DUAL_VAL_RE.match(raw_value_text.strip())
        if slash:
            left_val, right_val = slash.group(1), slash.group(2)
    elif re.search(r"右\s*/\s*左", cleaned_name):
        slash = _VISION_DUAL_VAL_RE.match(raw_value_text.strip())
        if slash:
            right_val, left_val = slash.group(1), slash.group(2)

    if not left_val or not right_val:
        return None

    is_uncorrected = "裸" in cleaned_name
    l_spec = SPECS_BY_CANONICAL_CODE[
        "VISION_UNCORRECTED_L" if is_uncorrected else "VISION_CORRECTED_L"
    ]
    r_spec = SPECS_BY_CANONICAL_CODE[
        "VISION_UNCORRECTED_R" if is_uncorrected else "VISION_CORRECTED_R"
    ]
    ref_low = _parse_vision_ref_low(raw_ref_range)
    group_id = source_group_id or _make_source_group_id(raw_name, raw_value_text)
    origin_note = _append_note(notes, f"拆分自 {raw_name}: {raw_value_text}")

    items: list[NormalizedIndicator] = []
    for spec, eye_val in ((l_spec, left_val), (r_spec, right_val)):
        dec_num, dec_text, _ = _convert_vision_to_decimal(eye_val)
        st = evaluate_indicator_status(dec_num, dec_text, ref_low, None, value_type="numeric")
        items.append(
            NormalizedIndicator(
                category=spec.category,
                name=spec.canonical_name,
                canonical_name=spec.canonical_name,
                canonical_code=spec.canonical_code,
                code=spec.code,
                value_type="numeric",
                value_num=dec_num,
                value_text=dec_text,
                unit=None,
                ref_low=ref_low,
                ref_high=None,
                ref_range=raw_ref_range,
                status=st,
                notes=origin_note,
                raw_category=raw_category,
                raw_name=raw_name,
                raw_value_text=raw_value_text,
                raw_unit=raw_unit,
                raw_ref_range=raw_ref_range,
                source_group_id=group_id,
            )
        )
    return items


def expand_and_normalize_indicator(
    *,
    name: str,
    value_text: str,
    code: str | None = None,
    category: str | None = None,
    unit: str | None = None,
    ref_range: str | None = None,
    status: str | None = None,
    notes: str | None = None,
    gender: str | None = None,
    raw_category: str | None = None,
    raw_name: str | None = None,
    raw_value_text: str | None = None,
    raw_unit: str | None = None,
    raw_ref_range: str | None = None,
    source_group_id: str | None = None,
    canonical_name_override: str | None = None,
    allow_split: bool = True,
    prefer_raw: bool = True,
    category_override: str | None = None,
) -> list[NormalizedIndicator]:
    """规整并按需拆分单条原始指标（如血压 120/80、复合视力），保留完整 raw_* 原文。"""
    clean_name_in = name.strip()[:200]
    clean_val_in = str(value_text).strip()[:2000]
    clean_unit_in = unit.strip() if unit and unit.strip() else None
    clean_ref_in = ref_range.strip() if ref_range and ref_range.strip() else None
    clean_cat_in = category.strip() if category and category.strip() else None

    stored_raw_name = (
        raw_name.strip()[:200] if (raw_name is not None and raw_name.strip()) else clean_name_in
    )
    stored_raw_val = (
        str(raw_value_text).strip()[:2000] if raw_value_text is not None else clean_val_in
    )
    stored_raw_unit = (
        (raw_unit.strip() if (raw_unit and raw_unit.strip()) else None)
        if raw_unit is not None
        else clean_unit_in
    )
    stored_raw_ref = (
        (raw_ref_range.strip() if (raw_ref_range and raw_ref_range.strip()) else None)
        if raw_ref_range is not None
        else clean_ref_in
    )
    stored_raw_cat = (
        (raw_category.strip() if (raw_category and raw_category.strip()) else None)
        if raw_category is not None
        else clean_cat_in
    )

    if prefer_raw:
        src_name = stored_raw_name
        src_val = stored_raw_val
        src_unit = stored_raw_unit
        src_ref = stored_raw_ref
        src_cat = stored_raw_cat
    else:
        src_name = clean_name_in
        src_val = clean_val_in
        src_unit = clean_unit_in
        src_ref = clean_ref_in
        src_cat = clean_cat_in

    clean_notes = notes.strip() if notes and notes.strip() else None

    if not src_name:
        return []

    if allow_split:
        # 1. 血压复合拆分
        bp_pair = _build_bp_pair(
            raw_name=src_name,
            raw_value_text=src_val,
            raw_unit=src_unit,
            raw_ref_range=src_ref,
            raw_category=src_cat,
            notes=clean_notes,
            source_group_id=source_group_id,
        )
        if bp_pair is not None:
            return bp_pair

        # 2. 复合视力拆分
        vis_pair = _build_composite_vision_pair(
            raw_name=src_name,
            raw_value_text=src_val,
            raw_unit=src_unit,
            raw_ref_range=src_ref,
            raw_category=src_cat,
            notes=clean_notes,
            source_group_id=source_group_id,
        )
        if vis_pair is not None:
            return vis_pair

    # 3. 单项规整
    spec = _resolve_spec_with_context(
        src_name,
        code,
        raw_category=src_cat,
        value_text=src_val,
        unit=src_unit,
        ref_range=src_ref,
    )

    if spec is not None:
        canonical_name = spec.canonical_name
        canonical_code: str | None = spec.canonical_code
        norm_code: str | None = spec.code
        resolved_cat = spec.category
    else:
        canonical_name = _normalize_display_name(src_name)
        canonical_code = None
        norm_code = code.strip() if code and code.strip() else None
        norm_cat = normalize_category(src_cat)
        inferred_cat = infer_category(canonical_name, norm_code)
        resolved_cat = norm_cat if norm_cat != "其他" else inferred_cat

    if category_override:
        cleaned_cat_override = category_override.strip()
        if cleaned_cat_override in CATEGORIES and cleaned_cat_override != "其他":
            resolved_cat = cleaned_cat_override

    if canonical_name_override and canonical_name_override.strip() and spec is None:
        canonical_name = canonical_name_override.strip()

    # 视力单项换算为小数制
    converted = False
    if canonical_code and canonical_code.startswith("VISION_"):
        dec_num, dec_text, converted = _convert_vision_to_decimal(src_val)
        ref_low = _parse_vision_ref_low(src_ref)
        ref_high: float | None = None
        resolved_unit: str | None = None
        resolved_ref = src_ref
        value_num = dec_num
        value_text_out = dec_text
        value_type: ValueType = "numeric"
        resolved_notes = clean_notes
    else:
        raw_num = parse_numeric_value(src_val)
        ref_low, ref_high = parse_reference_range(src_ref, gender=gender)
        value_type = _infer_value_type(spec, raw_num, src_val)
        (
            value_num,
            value_text_out,
            resolved_unit,
            ref_low,
            ref_high,
            resolved_ref,
            resolved_notes,
            converted,
        ) = _apply_unit_conversion_and_check(
            spec,
            value_num=raw_num,
            value_text=src_val,
            unit=src_unit,
            ref_low=ref_low,
            ref_high=ref_high,
            ref_range=src_ref,
            notes=clean_notes,
        )

    resolved_status = evaluate_indicator_status(
        value_num,
        value_text_out,
        ref_low,
        ref_high,
        status,
        value_type=value_type,
    )

    return [
        NormalizedIndicator(
            category=resolved_cat or "其他",
            name=src_name,
            canonical_name=canonical_name,
            canonical_code=canonical_code,
            code=norm_code,
            value_type=value_type,
            value_num=value_num,
            value_text=value_text_out,
            unit=resolved_unit,
            ref_low=ref_low,
            ref_high=ref_high,
            ref_range=resolved_ref,
            status=resolved_status,
            notes=resolved_notes,
            raw_category=stored_raw_cat,
            raw_name=stored_raw_name,
            raw_value_text=stored_raw_val,
            raw_unit=stored_raw_unit,
            raw_ref_range=stored_raw_ref,
            source_group_id=source_group_id,
            converted=converted,
        )
    ]
