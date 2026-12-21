"""indicator_normalizer 模块单元测试。"""

import pytest

from family_doctor.services.indicator_normalizer import (
    INDICATOR_ALIASES,
    evaluate_indicator_status,
    expand_and_normalize_indicator,
    normalize_category,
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


def test_parse_reference_range_double_dash_fullwidth_gender_and_tiers() -> None:
    # 双连字符不应把第二根 '-' 当作负号
    assert parse_reference_range("40--75") == (40.0, 75.0)
    assert parse_reference_range("125--350") == (125.0, 350.0)
    assert parse_reference_range("1.8--6.3") == (1.8, 6.3)
    # 全角符号
    assert parse_reference_range("＞3") == (3.0, None)
    assert parse_reference_range("＜85") == (None, 85.0)
    # 男女双区间
    assert parse_reference_range("男≤90 女≤80", gender="male") == (None, 90.0)
    assert parse_reference_range("男≤90 女≤80", gender="female") == (None, 80.0)
    assert parse_reference_range("男＜85；女＜80", gender="male") == (None, 85.0)
    assert parse_reference_range("男≤0.9；女≤0.85", gender="female") == (None, 0.85)
    assert parse_reference_range("男≤90 女≤80", gender=None) == (None, None)
    # 分档阈值串
    assert parse_reference_range("阴性:<0.9;阳性:>=1.0;灰区:0.9-1.0") == (None, 0.9)
    assert parse_reference_range("阴性:<10;阳性:>=10") == (None, 10.0)
    assert parse_reference_range("阴性≤99") == (None, 99.0)


def test_expand_blood_pressure_and_vision_4_slots() -> None:
    bp_items = expand_and_normalize_indicator(
        name="收缩压/舒张压",
        value_text="169/98",
        unit="mmHg",
        category="体格检查",
    )
    assert len(bp_items) == 2
    assert bp_items[0].canonical_code == "BP_SBP"
    assert bp_items[0].value_num == 169.0
    assert bp_items[0].status == "high"
    assert bp_items[1].canonical_code == "BP_DBP"
    assert bp_items[1].value_num == 98.0
    assert bp_items[1].status == "high"
    assert bp_items[0].source_group_id == bp_items[1].source_group_id

    # 125/73 不应把舒张压 73 连带标为异常
    bp_border = expand_and_normalize_indicator(
        name="血压",
        value_text="125/73",
        unit="mmHg",
        status="abnormal",
        notes="正常高值血压",
    )
    assert len(bp_border) == 2
    assert bp_border[0].status == "normal"
    assert bp_border[1].status == "normal"

    # 视力 4 槽位 + 小数制换算 + 双制式 4.8/0.6 + 免做保留
    va_dual = expand_and_normalize_indicator(
        name="右眼矫正视力",
        value_text="4.8/0.6",
        ref_range="5.0/1.0",
        category="体格检查",
    )
    assert va_dual[0].canonical_code == "VISION_CORRECTED_R"
    assert va_dual[0].value_num == 0.6
    assert va_dual[0].ref_low == 1.0
    assert va_dual[0].status == "low"
    assert va_dual[0].raw_value_text == "4.8/0.6"

    # 未注明裸眼/矫正的默认归矫正视力
    va_default = expand_and_normalize_indicator(name="左眼视力", value_text="5.0")
    assert va_default[0].canonical_name == "左眼矫正视力"
    assert va_default[0].value_num == 1.0

    # 戴镜视力归矫正视力，裸眼归裸眼
    assert (
        expand_and_normalize_indicator(name="戴镜视力右", value_text="1.0")[0].canonical_name
        == "右眼矫正视力"
    )
    va_not_done = expand_and_normalize_indicator(name="右眼视力（裸）", value_text="免做")
    assert va_not_done[0].canonical_name == "右眼裸眼视力"
    assert va_not_done[0].status == "not_done"
    assert va_not_done[0].value_num is None


def test_specimen_context_isolation_and_category_mapping() -> None:
    # 尿常规葡萄糖 / 白细胞 / 红细胞 / 胆红素绝不串台
    u_glu = expand_and_normalize_indicator(
        name="葡萄糖", value_text="norm", ref_range="norm", category="血糖"
    )
    assert u_glu[0].canonical_name == "尿葡萄糖 (UGLU)"
    assert u_glu[0].category == "尿常规"

    u_wbc = expand_and_normalize_indicator(
        name="白细胞", value_text="neg", ref_range="neg", category="血常规"
    )
    assert u_wbc[0].canonical_name == "尿白细胞 (LEU)"
    assert u_wbc[0].category == "尿常规"

    u_rbc = expand_and_normalize_indicator(
        name="红细胞", value_text="++", ref_range="neg", category="血常规"
    )
    assert u_rbc[0].canonical_name == "尿潜血 (BLD)"
    assert u_rbc[0].category == "尿常规"
    assert u_rbc[0].status == "abnormal"

    u_wbc_hpf = expand_and_normalize_indicator(
        name="尿白细胞(HPF)", value_text="13", unit="个/HP", category="血常规"
    )
    assert u_wbc_hpf[0].canonical_name == "尿白细胞镜检 (WBC/HPF)"
    assert u_wbc_hpf[0].category == "尿常规"

    u_bil = expand_and_normalize_indicator(
        name="胆红素", value_text="neg", ref_range="neg", category="肝功能"
    )
    assert u_bil[0].canonical_name == "尿胆红素 (UBIL)"
    assert u_bil[0].category == "尿常规"

    # 血流变压积 vs 血常规 HCT 隔离
    hemo_hct = expand_and_normalize_indicator(
        name="红细胞压积（血粘度）", value_text="0.40", unit="L/L", category="血常规"
    )
    assert hemo_hct[0].canonical_name == "血流变红细胞压积"
    assert hemo_hct[0].category == "血流变"

    # 碳14尿素呼气试验归入感染与胃肠
    c14 = expand_and_normalize_indicator(
        name="碳14-尿素呼气试验", value_text="50", category="肾功能"
    )
    assert c14[0].canonical_name == "碳14尿素呼气试验"
    assert c14[0].category == "感染与胃肠"

    # 大类收敛
    assert normalize_category("血流变测定") == "血流变"
    assert normalize_category("圆锥角膜筛查") == "眼科检查"
    assert normalize_category("尿镜检") == "尿常规"
    assert normalize_category("凝血四项") == "凝血功能"


def test_unit_conversion_table_shift_warning_and_text_status() -> None:
    ua = expand_and_normalize_indicator(
        name="尿酸", value_text="4.20", unit="mg/dl", ref_range="2.61-7.19", category="肾功能"
    )[0]
    assert ua.unit == "μmol/L"
    assert ua.value_num == pytest.approx(249.8, abs=0.2)
    assert ua.raw_unit == "mg/dl"
    assert ua.raw_value_text == "4.20"

    hct = expand_and_normalize_indicator(
        name="红细胞比容",
        value_text="0.470",
        unit="L/L",
        ref_range="0.400—0.500",
        category="血常规",
    )[0]
    assert hct.unit == "%"
    assert hct.value_num == 47.0

    pr = expand_and_normalize_indicator(
        name="PR间期", value_text="0.16", unit="s", category="心电图"
    )[0]
    assert pr.unit == "ms"
    assert pr.value_num == 160.0

    # OCR 错别字单位清洗
    ua_ocr = expand_and_normalize_indicator(
        name="血清尿酸", value_text="243.0", unit="μmoI/L", category="肾功能"
    )[0]
    assert ua_ocr.unit == "μmol/L"

    # 疑似表格错行单位只告警、不盲目换算
    mch = expand_and_normalize_indicator(
        name="平均红细胞血红蛋白含量", value_text="31.8", unit="fL", category="血常规"
    )[0]
    assert mch.value_num == 31.8
    assert mch.notes is not None and "错行" in mch.notes

    # 长文本超声结论不因“减低”误判为 low
    echo = expand_and_normalize_indicator(
        name="超声心动图",
        value_text="二尖瓣轻度返流,左室舒张功能减低",
        status="low",
        category="影像检查",
    )[0]
    assert echo.value_type == "text"
    assert echo.status == "abnormal"


def test_review_round1_regressions() -> None:
    # 1. 双侧区间下不等号检出限先判超限异常
    assert evaluate_indicator_status(None, ">600", 0.0, 34.0) == "high"
    assert evaluate_indicator_status(None, "<5", 12.0, 22.0) == "low"
    assert evaluate_indicator_status(None, "<0.5", None, 5.0) == "normal"
    assert evaluate_indicator_status(None, ">34", None, 34.0) == "high"

    # 2. "未检出" / "未查见" / "未见血流信号" 不被误判为 not_done 或 normal
    assert evaluate_indicator_status(None, "未检出", None, None, "normal") == "normal"
    assert (
        evaluate_indicator_status(
            None, "双肾未查见明显异常", None, None, "normal", value_type="text"
        )
        == "normal"
    )
    assert (
        evaluate_indicator_status(
            None, "左叶甲状腺囊性结节 0.3cm，未检出钙化", None, None, "abnormal", value_type="text"
        )
        == "abnormal"
    )
    assert (
        evaluate_indicator_status(
            None, "左叶囊性结节 0.2×0.15cm，未见血流信号", None, None, None, value_type="text"
        )
        == "abnormal"
    )
    assert evaluate_indicator_status(None, "未见", None, None, None) == "normal"
    assert evaluate_indicator_status(None, "免做", None, None, "normal") == "not_done"
    assert evaluate_indicator_status(None, "未检", None, None, "normal") == "not_done"

    # 3. value_num is None 时（如 '< 10.0 mg/dl'）不做半成品单位/参考区间换算
    ua_ineq = expand_and_normalize_indicator(
        name="尿酸", value_text="< 10.0", unit="mg/dl", ref_range="2.61-7.19", category="肾功能"
    )[0]
    assert ua_ineq.value_num is None
    assert ua_ineq.unit == "mg/dL"
    assert ua_ineq.ref_range == "2.61-7.19"
    assert ua_ineq.converted is False

    # 4. "糖尿病筛查" 下的 mmol/L 葡萄糖不误判为尿葡萄糖
    glu_dm = expand_and_normalize_indicator(
        name="葡萄糖", value_text="5.6", unit="mmol/L", ref_range="3.9-6.1", category="糖尿病筛查"
    )[0]
    assert glu_dm.canonical_name == "空腹血糖 (GLU)"
    assert glu_dm.category == "血糖"

    # 5. "舒张压/收缩压" 80/120 正确互换拆分
    bp_rev = expand_and_normalize_indicator(
        name="舒张压/收缩压", value_text="80/120", unit="mmHg", ref_range="60-90/90-140"
    )
    assert len(bp_rev) == 2
    assert bp_rev[0].canonical_code == "BP_SBP" and bp_rev[0].value_num == 120.0
    assert bp_rev[1].canonical_code == "BP_DBP" and bp_rev[1].value_num == 80.0
    assert bp_rev[0].ref_range == "90-140"
    assert bp_rev[1].ref_range == "60-90"
