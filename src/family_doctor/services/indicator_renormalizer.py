"""历史体检指标无损重洗引擎（预览 + 幂等事务应用）。"""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from family_doctor.routers.deps import load_json_list
from family_doctor.services.indicator_normalizer import (
    NormalizedIndicator,
    build_indicator_dedupe_key,
    expand_and_normalize_indicator,
    is_invoice_like_indicator,
)

_INVOICE_DOC_RE = re.compile(r"(?:收费票据|医疗收费|发票|收据|收费凭证|门诊收费)")
_MAX_SAMPLES = 30
_FALSE_ABNORMAL_STATUSES = frozenset({"high", "low"})


@dataclass
class _SourceGroup:
    record_id: str
    member_id: str
    member_gender: str | None
    record_title: str | None
    record_is_invoice: bool
    measured_at: str | None
    existing_rows: list[dict[str, Any]]
    raw_category: str | None
    raw_name: str
    raw_value_text: str
    raw_unit: str | None
    raw_ref_range: str | None
    code: str | None
    explicit_status: str | None
    notes: str | None
    source_group_id: str | None


def _row_is_invoice_doc(row: dict[str, Any]) -> bool:
    tags = (
        load_json_list(row.get("record_tags"))
        if isinstance(row.get("record_tags"), str)
        else (row.get("record_tags") if isinstance(row.get("record_tags"), list) else [])
    )
    if any("发票" in str(t) or "票据" in str(t) for t in tags):
        return True
    haystack = f"{row.get('record_title') or ''}"
    return bool(_INVOICE_DOC_RE.search(haystack))


def _dedupe_key(item: NormalizedIndicator) -> tuple[str, str, str]:
    return build_indicator_dedupe_key(
        item.canonical_name, item.value_num, item.value_text, item.unit
    )


def _is_richer(cand: NormalizedIndicator, exist: NormalizedIndicator) -> bool:
    cand_score = (1 if cand.ref_range else 0, len(cand.value_text or ""), 1 if cand.notes else 0)
    exist_score = (
        1 if exist.ref_range else 0,
        len(exist.value_text or ""),
        1 if exist.notes else 0,
    )
    return cand_score > exist_score


def _clean_original_note(note: str | None) -> str | None:
    """移除旧的自动拆分溯源说明，确保重复重洗不会叠加重复备注。"""
    if not note:
        return None
    parts = [p.strip() for p in note.split("；") if p.strip()]
    kept = [
        p
        for p in parts
        if not p.startswith("拆分自 ") and not p.startswith("单位疑似原报告表格错行")
    ]
    return "；".join(kept) if kept else None


def _build_source_groups(rows: list[dict[str, Any]]) -> list[_SourceGroup]:
    """按 (record_id, source_group_id) 还原复合源组，保证重复重洗幂等。"""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    singles: list[dict[str, Any]] = []
    for row in rows:
        gid = (row.get("source_group_id") or "").strip()
        if gid:
            grouped[(str(row["record_id"]), gid)].append(row)
        else:
            singles.append(row)

    groups: list[_SourceGroup] = []
    for row in singles:
        raw_cat = (
            row.get("raw_category") if row.get("raw_category") is not None else row.get("category")
        )
        raw_name = row.get("raw_name") if row.get("raw_name") is not None else row.get("name")
        raw_val = (
            row.get("raw_value_text")
            if row.get("raw_value_text") is not None
            else row.get("value_text")
        )
        raw_unit = row.get("raw_unit") if row.get("raw_unit") is not None else row.get("unit")
        raw_ref = (
            row.get("raw_ref_range")
            if row.get("raw_ref_range") is not None
            else row.get("ref_range")
        )
        groups.append(
            _SourceGroup(
                record_id=str(row["record_id"]),
                member_id=str(row["member_id"]),
                member_gender=str(row["member_gender"]) if row.get("member_gender") else None,
                record_title=str(row["record_title"]) if row.get("record_title") else None,
                record_is_invoice=_row_is_invoice_doc(row),
                measured_at=str(row["measured_at"]) if row.get("measured_at") else None,
                existing_rows=[row],
                raw_category=str(raw_cat) if raw_cat is not None else None,
                raw_name=str(raw_name or ""),
                raw_value_text=str(raw_val or ""),
                raw_unit=str(raw_unit) if raw_unit is not None else None,
                raw_ref_range=str(raw_ref) if raw_ref is not None else None,
                code=str(row["code"]) if row.get("code") else None,
                explicit_status=str(row["status"]) if row.get("status") else None,
                notes=_clean_original_note(str(row["notes"]) if row.get("notes") else None),
                source_group_id=None,
            )
        )

    for (record_id, gid), g_rows in grouped.items():
        if len(g_rows) < 2:
            # 孤立残缺组（另一侧子项已被删除或编辑解绑）：退化为独立单行，防止复活旧子项
            row = g_rows[0]
            groups.append(
                _SourceGroup(
                    record_id=record_id,
                    member_id=str(row["member_id"]),
                    member_gender=str(row["member_gender"]) if row.get("member_gender") else None,
                    record_title=str(row["record_title"]) if row.get("record_title") else None,
                    record_is_invoice=_row_is_invoice_doc(row),
                    measured_at=str(row["measured_at"]) if row.get("measured_at") else None,
                    existing_rows=[row],
                    raw_category=str(row["category"]) if row.get("category") is not None else None,
                    raw_name=str(row.get("name") or ""),
                    raw_value_text=str(row.get("value_text") or ""),
                    raw_unit=str(row["unit"]) if row.get("unit") is not None else None,
                    raw_ref_range=str(row["ref_range"])
                    if row.get("ref_range") is not None
                    else None,
                    code=str(row["code"]) if row.get("code") else None,
                    explicit_status=str(row["status"]) if row.get("status") else None,
                    notes=_clean_original_note(str(row["notes"]) if row.get("notes") else None),
                    source_group_id=None,
                )
            )
            continue

        first = g_rows[0]
        raw_cat = (
            first.get("raw_category")
            if first.get("raw_category") is not None
            else first.get("category")
        )
        raw_name = first.get("raw_name") if first.get("raw_name") is not None else first.get("name")
        raw_val = (
            first.get("raw_value_text")
            if first.get("raw_value_text") is not None
            else first.get("value_text")
        )
        raw_unit = first.get("raw_unit") if first.get("raw_unit") is not None else first.get("unit")
        raw_ref = (
            first.get("raw_ref_range")
            if first.get("raw_ref_range") is not None
            else first.get("ref_range")
        )
        merged_note_parts: list[str] = []
        seen_notes: set[str] = set()
        for g_row in g_rows:
            cleaned = _clean_original_note(str(g_row["notes"]) if g_row.get("notes") else None)
            if not cleaned:
                continue
            for part in cleaned.split("；"):
                p = part.strip()
                if p and p not in seen_notes:
                    seen_notes.add(p)
                    merged_note_parts.append(p)
        groups.append(
            _SourceGroup(
                record_id=record_id,
                member_id=str(first["member_id"]),
                member_gender=str(first["member_gender"]) if first.get("member_gender") else None,
                record_title=str(first["record_title"]) if first.get("record_title") else None,
                record_is_invoice=_row_is_invoice_doc(first),
                measured_at=str(first["measured_at"]) if first.get("measured_at") else None,
                existing_rows=g_rows,
                raw_category=str(raw_cat) if raw_cat is not None else None,
                raw_name=str(raw_name or ""),
                raw_value_text=str(raw_val or ""),
                raw_unit=str(raw_unit) if raw_unit is not None else None,
                raw_ref_range=str(raw_ref) if raw_ref is not None else None,
                code=None,
                explicit_status=None,
                notes="；".join(merged_note_parts) if merged_note_parts else None,
                source_group_id=gid,
            )
        )
    return groups


def _row_matches_normalized(
    row: dict[str, Any], norm: NormalizedIndicator, measured_at: str | None
) -> bool:
    return (
        str(row["category"] or "") == norm.category
        and str(row["name"] or "") == norm.name
        and str(row["canonical_name"] or "") == norm.canonical_name
        and (row["canonical_code"] or None) == norm.canonical_code
        and (row["code"] or None) == norm.code
        and str(row["value_type"] or "numeric") == norm.value_type
        and row["value_num"] == norm.value_num
        and str(row["value_text"] or "") == norm.value_text
        and (row["unit"] or None) == norm.unit
        and row["ref_low"] == norm.ref_low
        and row["ref_high"] == norm.ref_high
        and (row["ref_range"] or None) == norm.ref_range
        and str(row["status"] or "") == norm.status
        and (row["measured_at"] or None) == measured_at
        and (row["notes"] or None) == norm.notes
        and (row["raw_category"] or None) == norm.raw_category
        and (row["raw_name"] or None) == norm.raw_name
        and (row["raw_value_text"] or None) == norm.raw_value_text
        and (row["raw_unit"] or None) == norm.raw_unit
        and (row["raw_ref_range"] or None) == norm.raw_ref_range
        and (row["source_group_id"] or None) == norm.source_group_id
    )


def _fetch_all_rows(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT i.*, m.gender AS member_gender,
               r.title AS record_title, r.tags AS record_tags, r.visit_date AS record_visit_date
        FROM checkup_indicators i
        JOIN members m ON m.id = i.member_id
        JOIN medical_records r ON r.id = i.record_id
        ORDER BY i.record_id ASC, i.created_at ASC, i.rowid ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def _simulate_renormalize(
    rows: list[dict[str, Any]],
    *,
    remove_invoice_items: bool,
) -> tuple[
    dict[str, Any],
    list[tuple[str, dict[str, Any]]],
    list[tuple[dict[str, Any], NormalizedIndicator, str | None]],
    list[str],
    int,
]:
    """返回 (stats_dict, to_insert, to_update, to_delete_ids, unchanged_count)。"""
    groups = _build_source_groups(rows)

    unique_canon_before = {str(r["canonical_name"]) for r in rows}
    unique_cat_before = {str(r["category"]) for r in rows}
    final_canon_after: set[str] = set()
    final_cat_after: set[str] = set()

    split_source_count = 0
    split_output_count = 0
    unit_converted_count = 0
    status_fixed_count = 0
    false_abnormal_fixed_count = 0
    category_fixed_count = 0
    canonical_changed_count = 0
    deduped_count = 0
    invoice_items_count = 0
    invoice_items_removed = 0
    samples: list[dict[str, Any]] = []

    def add_sample(
        title: str | None, measured_at: str | None, change_type: str, before: str, after: str
    ) -> None:
        if len(samples) < _MAX_SAMPLES:
            samples.append(
                {
                    "record_title": title,
                    "measured_at": measured_at,
                    "change_type": change_type,
                    "before": before,
                    "after": after,
                }
            )

    # 先按 record 分组做同记录去重
    per_record_candidates: dict[
        str, list[tuple[_SourceGroup, NormalizedIndicator, dict[str, Any] | None]]
    ] = defaultdict(list)
    to_delete_ids: list[str] = []

    for grp in groups:
        is_inv = (
            is_invoice_like_indicator(
                category=grp.raw_category,
                name=grp.raw_name,
                unit=grp.raw_unit,
            )
            and grp.record_is_invoice
        )
        if is_inv:
            invoice_items_count += len(grp.existing_rows)
            if remove_invoice_items:
                invoice_items_removed += len(grp.existing_rows)
                for r in grp.existing_rows:
                    to_delete_ids.append(str(r["id"]))
                add_sample(
                    grp.record_title,
                    grp.measured_at,
                    "invoice_removed",
                    f"[{grp.raw_category or ''}] {grp.raw_name} = {grp.raw_value_text} {grp.raw_unit or ''}".strip(),
                    "移出指标表（明细已保留在记录正文）",
                )
                continue

        expanded = expand_and_normalize_indicator(
            name=grp.raw_name,
            value_text=grp.raw_value_text,
            code=grp.code,
            category=grp.raw_category,
            unit=grp.raw_unit,
            ref_range=grp.raw_ref_range,
            status=grp.explicit_status,
            notes=grp.notes,
            gender=grp.member_gender,
            raw_category=grp.raw_category,
            raw_name=grp.raw_name,
            raw_value_text=grp.raw_value_text,
            raw_unit=grp.raw_unit,
            raw_ref_range=grp.raw_ref_range,
            source_group_id=grp.source_group_id,
        )

        if len(expanded) > 1 and len(grp.existing_rows) == 1:
            split_source_count += 1
            split_output_count += len(expanded)
            old_r = grp.existing_rows[0]
            after_desc = " + ".join(
                f"{item.canonical_name}={item.value_text}{item.unit or ''}({item.status})"
                for item in expanded
            )
            add_sample(
                grp.record_title,
                grp.measured_at,
                "split",
                f"{old_r['name']} = {old_r['value_text']} {old_r['unit'] or ''} ({old_r['status']})".strip(),
                after_desc,
            )

        # 按现有行尽力一对一复用 id
        if len(expanded) == len(grp.existing_rows):
            for old_r, norm in zip(grp.existing_rows, expanded, strict=True):
                per_record_candidates[grp.record_id].append((grp, norm, old_r))
        else:
            existing_by_code = {
                str(r["canonical_code"]): r for r in grp.existing_rows if r.get("canonical_code")
            }
            used_ids: set[str] = set()
            for norm in expanded:
                matched_old = None
                if norm.canonical_code and norm.canonical_code in existing_by_code:
                    cand = existing_by_code[norm.canonical_code]
                    if str(cand["id"]) not in used_ids:
                        matched_old = cand
                        used_ids.add(str(cand["id"]))
                per_record_candidates[grp.record_id].append((grp, norm, matched_old))
            for r in grp.existing_rows:
                if str(r["id"]) not in used_ids:
                    to_delete_ids.append(str(r["id"]))

    to_insert: list[tuple[str, dict[str, Any]]] = []
    to_update: list[tuple[dict[str, Any], NormalizedIndicator, str | None]] = []
    unchanged_count = 0
    total_after = 0

    for _record_id, entries in per_record_candidates.items():
        dedup_map: dict[tuple[str, str, str], int] = {}
        kept: list[tuple[_SourceGroup, NormalizedIndicator, dict[str, Any] | None]] = []
        for grp, norm, old_r in entries:
            key = _dedupe_key(norm)
            if key in dedup_map:
                idx = dedup_map[key]
                prev_grp, prev_norm, prev_old = kept[idx]
                deduped_count += 1
                if _is_richer(norm, prev_norm):
                    if prev_old is not None:
                        to_delete_ids.append(str(prev_old["id"]))
                    kept[idx] = (grp, norm, old_r if old_r is not None else None)
                    add_sample(
                        grp.record_title,
                        grp.measured_at,
                        "deduped",
                        f"{prev_norm.canonical_name}={prev_norm.value_text} / {norm.value_text}",
                        f"保留：{norm.value_text}",
                    )
                else:
                    if old_r is not None:
                        to_delete_ids.append(str(old_r["id"]))
                    add_sample(
                        grp.record_title,
                        grp.measured_at,
                        "deduped",
                        f"{prev_norm.canonical_name}={prev_norm.value_text} / {norm.value_text}",
                        f"保留：{prev_norm.value_text}",
                    )
                continue
            dedup_map[key] = len(kept)
            kept.append((grp, norm, old_r))

        for grp, norm, old_r in kept:
            total_after += 1
            final_canon_after.add(norm.canonical_name)
            final_cat_after.add(norm.category)

            if old_r is None:
                to_insert.append(
                    (
                        uuid.uuid4().hex,
                        {
                            **norm.to_dict(),
                            "record_id": grp.record_id,
                            "member_id": grp.member_id,
                            "measured_at": grp.measured_at,
                        },
                    )
                )
                continue

            if _row_matches_normalized(old_r, norm, grp.measured_at):
                unchanged_count += 1
                continue

            # 统计变更原因
            old_cat = str(old_r["category"] or "")
            old_canon = str(old_r["canonical_name"] or "")
            old_unit = old_r["unit"] or None
            old_status = str(old_r["status"] or "")
            old_val = str(old_r["value_text"] or "")

            unit_changed = old_unit != norm.unit and old_val != norm.value_text
            if unit_changed:
                unit_converted_count += 1
                add_sample(
                    grp.record_title,
                    grp.measured_at,
                    "unit_converted",
                    f"{norm.canonical_name}: {old_val} {old_unit or ''}".strip(),
                    f"{norm.value_text} {norm.unit or ''}".strip(),
                )
            if old_status != norm.status:
                status_fixed_count += 1
                if old_status in _FALSE_ABNORMAL_STATUSES and norm.status == "normal":
                    false_abnormal_fixed_count += 1
                add_sample(
                    grp.record_title,
                    grp.measured_at,
                    "status_fixed",
                    f"{norm.canonical_name}={old_val} ({old_r['ref_range'] or '-'}) [{old_status}]",
                    f"[{norm.status}]",
                )
            if old_cat != norm.category:
                category_fixed_count += 1
                if old_canon == norm.canonical_name:
                    add_sample(
                        grp.record_title,
                        grp.measured_at,
                        "category_fixed",
                        f"[{old_cat}] {old_canon}",
                        f"[{norm.category}] {norm.canonical_name}",
                    )
            if old_canon != norm.canonical_name:
                canonical_changed_count += 1
                add_sample(
                    grp.record_title,
                    grp.measured_at,
                    "canonical_merged",
                    f"[{old_cat}] {old_canon}",
                    f"[{norm.category}] {norm.canonical_name}",
                )

            to_update.append((old_r, norm, grp.measured_at))

    stats: dict[str, Any] = {
        "total_before": len(rows),
        "total_after": total_after,
        "unique_canonical_before": len(unique_canon_before),
        "unique_canonical_after": len(final_canon_after),
        "unique_category_before": len(unique_cat_before),
        "unique_category_after": len(final_cat_after),
        "split_source_count": split_source_count,
        "split_output_count": split_output_count,
        "unit_converted_count": unit_converted_count,
        "status_fixed_count": status_fixed_count,
        "false_abnormal_fixed_count": false_abnormal_fixed_count,
        "category_fixed_count": category_fixed_count,
        "canonical_changed_count": canonical_changed_count,
        "deduped_count": deduped_count,
        "invoice_items_count": invoice_items_count,
        "invoice_items_removed": invoice_items_removed,
        "samples": samples,
    }
    return stats, to_insert, to_update, to_delete_ids, unchanged_count


def preview_renormalize(conn: Any, *, remove_invoice_items: bool = True) -> dict[str, Any]:
    """只读模拟历史指标重洗，返回统计与抽样变更。"""
    rows = _fetch_all_rows(conn)
    stats, _ins, _upd, _del, _unchanged = _simulate_renormalize(
        rows, remove_invoice_items=remove_invoice_items
    )
    return stats


def apply_renormalize(conn: Any, *, remove_invoice_items: bool = True) -> dict[str, Any]:
    """在当前 BEGIN IMMEDIATE 事务内幂等执行历史指标无损重洗。"""
    rows = _fetch_all_rows(conn)
    stats, to_insert, to_update, to_delete_ids, unchanged_count = _simulate_renormalize(
        rows, remove_invoice_items=remove_invoice_items
    )

    if to_delete_ids:
        unique_del_ids = list(dict.fromkeys(to_delete_ids))
        for start in range(0, len(unique_del_ids), 400):
            chunk = unique_del_ids[start : start + 400]
            placeholders = ",".join("?" for _ in chunk)
            conn.execute(f"DELETE FROM checkup_indicators WHERE id IN ({placeholders})", chunk)

    for old_r, norm, measured_at in to_update:
        conn.execute(
            """
            UPDATE checkup_indicators
            SET category = ?, name = ?, canonical_name = ?, canonical_code = ?, code = ?,
                value_type = ?, value_num = ?, value_text = ?, unit = ?,
                ref_low = ?, ref_high = ?, ref_range = ?, status = ?,
                measured_at = ?, notes = ?,
                raw_category = ?, raw_name = ?, raw_value_text = ?, raw_unit = ?, raw_ref_range = ?,
                source_group_id = ?
            WHERE id = ?
            """,
            (
                norm.category,
                norm.name,
                norm.canonical_name,
                norm.canonical_code,
                norm.code,
                norm.value_type,
                norm.value_num,
                norm.value_text,
                norm.unit,
                norm.ref_low,
                norm.ref_high,
                norm.ref_range,
                norm.status,
                measured_at,
                norm.notes,
                norm.raw_category,
                norm.raw_name,
                norm.raw_value_text,
                norm.raw_unit,
                norm.raw_ref_range,
                norm.source_group_id,
                str(old_r["id"]),
            ),
        )

    for new_id, data in to_insert:
        conn.execute(
            """
            INSERT INTO checkup_indicators (
                id, record_id, member_id, category, name, canonical_name, canonical_code, code,
                value_type, value_num, value_text, unit, ref_low, ref_high, ref_range,
                status, measured_at, notes,
                raw_category, raw_name, raw_value_text, raw_unit, raw_ref_range, source_group_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id,
                data["record_id"],
                data["member_id"],
                data["category"],
                data["name"],
                data["canonical_name"],
                data["canonical_code"],
                data["code"],
                data["value_type"],
                data["value_num"],
                data["value_text"],
                data["unit"],
                data["ref_low"],
                data["ref_high"],
                data["ref_range"],
                data["status"],
                data["measured_at"],
                data["notes"],
                data["raw_category"],
                data["raw_name"],
                data["raw_value_text"],
                data["raw_unit"],
                data["raw_ref_range"],
                data["source_group_id"],
            ),
        )

    return {
        **stats,
        "inserted_count": len(to_insert),
        "updated_count": len(to_update),
        "deleted_count": len(set(to_delete_ids)),
        "unchanged_count": unchanged_count,
    }
