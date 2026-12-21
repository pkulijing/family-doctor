"""indicator_normalizer 模块单元测试。"""

import pytest

from family_doctor.services.indicator_normalizer import (
    INDICATOR_ALIASES,
    evaluate_indicator_status,
    normalize_indicator_name,
    parse_numeric_value,
    parse_reference_range,
)


def test_alias_table_has_at_least_60_entries() -> None:
    assert len(INDICATOR_ALIASES) >= 60


@pytest.mark.parametrize(
    ("raw_name", "raw_code", "expected_canonical", "expected_category"),
    [
        ("谷丙转氨酶", None, "丙氨酸氨基转移酶 (ALT)", "肝功能"),
        ("丙氨酸氨基转移酶(ALT)", None, "丙氨酸氨基转移酶 (ALT)", "肝功能"),
        ("ALT", "ALT", "丙氨酸氨基转移酶 (ALT)", "肝功能"),
        ("空腹血糖", None, "空腹血糖 (GLU)", "血糖"),
        ("GLU", None, "空腹血糖 (GLU)", "血糖"),
        ("总胆固醇", "TC", "总胆固醇 (TC)", "血脂"),
        ("低密度脂蛋白胆固醇", "LDL-C", "低密度脂蛋白胆固醇 (LDL-C)", "血脂"),
        ("白细胞计数", "WBC", "白细胞计数 (WBC)", "血常规"),
        ("促甲状腺激素", "TSH", "促甲状腺激素 (TSH)", "甲状腺"),
        ("肌酐", "Cr", "肌酐 (Cr)", "肾功能"),
        ("尿酸", "UA", "尿酸 (UA)", "肾功能"),
    ],
)
def test_normalize_indicator_merges_cross_hospital_aliases(
    raw_name: str,
    raw_code: str | None,
    expected_canonical: str,
    expected_category: str,
) -> None:
    canonical, code, category = normalize_indicator_name(raw_name, raw_code)
    assert canonical == expected_canonical
    assert category == expected_category
    assert code is not None


def test_normalize_indicator_unknown_infers_category_or_fallback() -> None:
    canonical, code, category = normalize_indicator_name("维生素D总量", "VD")
    assert canonical == "维生素D总量"
    assert code == "VD"
    assert category == "其他"

    _, _, thyroid_cat = normalize_indicator_name("甲状腺球蛋白抗体")
    assert thyroid_cat == "甲状腺"


@pytest.mark.parametrize(
    ("value_text", "expected"),
    [
        ("5.4", 5.4),
        ("5.4 mmol/L", 5.4),
        ("1,234.5", 1234.5),
        ("+0.8", 0.8),
        ("-1.2", -1.2),
        ("<0.5", None),
        (">100", None),
        ("≤3.0", None),
        ("阴性", None),
        ("未见异常", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_numeric_value(value_text: str | None, expected: float | None) -> None:
    assert parse_numeric_value(value_text) == expected


@pytest.mark.parametrize(
    ("ref_range", "expected"),
    [
        ("3.9-6.1", (3.9, 6.1)),
        ("3.9 ~ 6.1", (3.9, 6.1)),
        ("3.9—6.1 mmol/L", (3.9, 6.1)),
        ("3.9–6.1", (3.9, 6.1)),
        ("3.9至6.1", (3.9, 6.1)),
        ("< 5.2", (None, 5.2)),
        ("<=5.2", (None, 5.2)),
        ("≤5.2", (None, 5.2)),
        (">1.0", (1.0, None)),
        (">=1.0", (1.0, None)),
        ("≥1.0", (1.0, None)),
        ("-2.0~2.0", (-2.0, 2.0)),
        ("阴性", (None, None)),
        ("", (None, None)),
        (None, (None, None)),
    ],
)
def test_parse_reference_range(
    ref_range: str | None,
    expected: tuple[float | None, float | None],
) -> None:
    assert parse_reference_range(ref_range) == expected


@pytest.mark.parametrize(
    ("value_num", "value_text", "ref_low", "ref_high", "explicit", "expected"),
    [
        (3.9, "3.9", 3.9, 6.1, None, "normal"),
        (6.1, "6.1", 3.9, 6.1, None, "normal"),
        (6.5, "6.5", 3.9, 6.1, None, "high"),
        (3.2, "3.2", 3.9, 6.1, None, "low"),
        (5.5, "5.5", None, 5.2, None, "high"),
        (4.8, "4.8", None, 5.2, None, "normal"),
        (0.8, "0.8", 1.0, None, None, "low"),
        (1.2, "1.2", 1.0, None, None, "normal"),
        (None, "阳性", None, None, None, "abnormal"),
        (None, "阴性", None, None, None, "normal"),
        (None, "轻度脂肪肝", None, None, None, "abnormal"),
        (None, "未见异常", None, None, None, "normal"),
        (None, "↑", None, None, None, "high"),
        (None, "↓", None, None, None, "low"),
        (None, "待复查", None, None, "abnormal", "abnormal"),
        (5.0, "5.0", 3.9, 6.1, "high", "normal"),
    ],
)
def test_evaluate_indicator_status(
    value_num: float | None,
    value_text: str,
    ref_low: float | None,
    ref_high: float | None,
    explicit: str | None,
    expected: str,
) -> None:
    assert evaluate_indicator_status(value_num, value_text, ref_low, ref_high, explicit) == expected
