"""Audit JSONL bằng pandas, chỉ đọc dataset; dùng chung với notebook.

    python -m scripts.audit_dataset

Exit codes: 0 = không có lỗi tự động chặn, 1 = lỗi chạy, 2 = audit BLOCKED.
PASS/WARN chỉ nói về các quy tắc tự động, không chứng nhận gold đúng toán học.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import random
import re
import subprocess
import sys
import unicodedata

import pandas as pd

from src.answer_extract import parse_number
from src.config import data_cfg, path
from src.reporting import new_report_run

AUDIT_VERSION = "1.0"
NORMALIZER_VERSION = "nfc-case-sensitive-intro-whitespace-v1"
REQUIRED = ("id", "source", "split", "question", "answer_type", "gold")
CHOICE = re.compile(
    r"^[^\S\r\n]*([A-D])(?:[^\S\r\n]*[.)：:][^\S\r\n]*|[^\S\r\n]+(?=[+-]?\d))",
    re.MULTILINE,
)
INTRO = re.compile(
    r"^(?:lựa chọn đáp án đúng nhất|em hãy chọn đáp án đúng nhất|chọn đáp án đúng nhất)"
    r"\s*[:.]?\s*", re.IGNORECASE,
)
NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?: \d{3})+|\d+)(?:[.,]\d+)*(?:\s*/\s*\d+)?")
FIGURE_HINT = re.compile(
    r"hình\s*(?:vẽ|bên|sau|dưới)|như\s*hình|bảng\s*(?:sau|dưới|biến\s*thiên)", re.IGNORECASE,
)
FINDING_COLUMNS = ["line", "id", "source", "split", "severity", "code", "detail"]


@dataclass
class AuditResult:
    summary: dict
    frame: pd.DataFrame
    findings: pd.DataFrame
    duplicate_groups: list[dict]
    review_sample: pd.DataFrame


def canonical_question(question: str) -> str:
    """Khóa ứng viên trùng; giữ hoa/thường, số, toán tử và số mũ Unicode.

    Không dùng NFKC vì x² có thể bị đổi thành x2. Các nhóm vẫn cần review;
    hàm này không khẳng định tương đương toán học hoặc tự loại dữ liệu.
    """
    text = INTRO.sub("", unicodedata.normalize("NFC", question).strip())
    text = re.sub("[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", "", text)


def extract_choices(question: str) -> list[tuple[str, str]]:
    matches = list(CHOICE.finditer(question))
    return [
        (match.group(1), question[match.end():matches[i + 1].start()
         if i + 1 < len(matches) else len(question)].strip())
        for i, match in enumerate(matches)
    ]


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _reject_constant(value):
    raise ValueError(f"JSON constant không hợp lệ: {value}")


def audit_dataset(input_path: str | Path, *, expected_sources=(), seed=20261129,
                  sample_per_source=10) -> AuditResult:
    if sample_per_source < 0:
        raise ValueError("sample_per_source phải không âm")
    input_path = Path(input_path).resolve()
    payload = input_path.read_bytes()
    text = payload.decode("utf-8")
    records, issues = [], []
    lines = text.splitlines()

    def finding(row, severity, code, detail):
        issues.append({
            "line": row["_line"],
            **{key: row.get(key) if isinstance(row.get(key), str) else None
               for key in ("id", "source", "split")},
            "severity": severity, "code": code, "detail": detail,
        })

    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line, parse_constant=_reject_constant)
            if not isinstance(row, dict):
                raise ValueError("Mỗi dòng phải là một JSON object")
        except ValueError as error:
            finding({"_line": line_no}, "ERROR", "invalid_json_record", str(error))
            continue
        row = {**row, "_line": line_no}
        records.append(row)
        for field in REQUIRED:
            if not _text(row.get(field)):
                finding(row, "ERROR", "invalid_required_field", f"{field}: cần chuỗi không rỗng")
        if _text(row.get("split")) and row["split"] not in {"train", "val", "test"}:
            finding(row, "ERROR", "invalid_split", repr(row["split"]))
        kind, gold, question = row.get("answer_type"), row.get("gold"), row.get("question")
        if _text(kind) and kind not in {"mcq", "number", "expr"}:
            finding(row, "ERROR", "invalid_answer_type", repr(kind))
        if kind == "number" and _text(gold):
            value = parse_number(gold)
            if not NUMBER.fullmatch(gold.strip()) or value is None or not math.isfinite(value):
                finding(row, "ERROR", "invalid_number_gold", "Gold cần là số hữu hạn, không kèm văn bản")
            elif re.fullmatch(r"[+-]?[1-9]\d{0,2}[.,]\d{3}", gold.strip()):
                finding(row, "WARN", "number_locale_review", "Cần xác minh dấu thập phân/phân cách hàng nghìn theo nguồn")
        if kind == "mcq" and _text(question):
            choices = extract_choices(question)
            labels = [label for label, _ in choices]
            if not 2 <= len(choices) <= 4:
                finding(row, "ERROR", "invalid_choice_count", f"Tìm thấy {len(choices)} lựa chọn; chấp nhận 2–4")
            repeated = [label for label, count in Counter(labels).items() if count > 1]
            if repeated:
                finding(row, "ERROR", "duplicate_choice_label", ", ".join(repeated))
            if any(not content for _, content in choices):
                finding(row, "ERROR", "empty_choice", "Lựa chọn không có nội dung")
            if _text(gold) and (gold not in {"A", "B", "C", "D"} or gold not in labels):
                finding(row, "ERROR", "invalid_mcq_gold", "Gold phải là nhãn A–D có trong lựa chọn")
            stem = question[:CHOICE.search(question).start()] if choices else question
            if re.search(r"\^[ \t]*[A-D][.)]", stem):
                finding(row, "WARN", "embedded_choice_marker", "Nhãn lựa chọn có thể lẫn vào đề")
        else:
            stem = question if isinstance(question, str) else ""
        if FIGURE_HINT.search(stem):
            finding(row, "WARN", "figure_table_review", "Rà soát tham chiếu hình/bảng có đủ dữ kiện hay không")

    if not records:
        finding({"_line": 0}, "ERROR", "empty_dataset", "Không có JSON object để kiểm tra")
    frame = pd.DataFrame.from_records(records)
    frame = frame.reindex(columns=list(dict.fromkeys([*frame.columns, *REQUIRED, "_line"])))
    for column in REQUIRED:
        frame[column] = frame[column].map(lambda value: value if isinstance(value, str) else pd.NA).astype("string")
    by_line = {row["_line"]: row for row in records}
    duplicate_ids = frame[frame["id"].notna() & frame["id"].duplicated(keep=False)]
    for line_no in duplicate_ids["_line"]:
        finding(by_line[line_no], "ERROR", "duplicate_id", "ID phải duy nhất")
    valid_questions = frame[frame["question"].fillna("").str.strip().ne("")].copy()
    valid_questions["_canonical"] = valid_questions["question"].map(canonical_question)
    duplicate_groups = []
    for key, group in valid_questions.groupby("_canonical", sort=True):
        if len(group) < 2:
            continue
        cross_split = group["split"].nunique() > 1
        gold_conflict = group["gold"].nunique() > 1
        group_id = "Q-" + hashlib.sha256(key.encode()).hexdigest()[:12]
        members = [{"line": int(row["_line"]), **{field: row.get(field) for field in REQUIRED}}
                   for row in (by_line[n] for n in group["_line"])]
        duplicate_groups.append({"group_id": group_id, "cross_split": bool(cross_split),
                                 "gold_conflict": bool(gold_conflict), "members": members})
        for line_no in group["_line"]:
            row = by_line[line_no]
            finding(row, "WARN", "duplicate_question", group_id)
            if cross_split:
                finding(row, "ERROR", "cross_split_duplicate", group_id)
            if gold_conflict:
                finding(row, "ERROR", "conflicting_gold", f"{group_id}: gold khác chuỗi, cần đối chiếu")

    findings = pd.DataFrame(issues, columns=FINDING_COLUMNS)
    if not findings.empty:
        findings = findings.sort_values(["line", "code"], kind="stable").reset_index(drop=True)
    source_counts = frame["source"].fillna("<missing>").value_counts().sort_index()
    split_counts = frame["split"].fillna("<missing>").value_counts().sort_index()
    distribution = (frame.assign(source=frame["source"].fillna("<missing>"),
                                 split=frame["split"].fillna("<missing>"))
                    .groupby(["source", "split"], sort=True).size())
    source_split = {}
    for (source, split), count in distribution.items():
        source_split.setdefault(source, {})[split] = int(count)
    missing_sources = [source for source in expected_sources if source not in source_counts.index]
    sample_rows, rng = [], random.Random(seed)
    source_order = list(dict.fromkeys([*expected_sources, *sorted(source_counts.index)]))
    for source in source_order:
        subset = [row for row in records if row.get("source") == source]
        for row in rng.sample(subset, min(sample_per_source, len(subset))):
            sample_rows.append({"line": row["_line"], **{field: row.get(field) for field in REQUIRED},
                                "explanation": row.get("explanation"), "review_status": "not_reviewed", "review_note": ""})
    review_sample = pd.DataFrame(sample_rows, columns=["line", *REQUIRED, "explanation", "review_status", "review_note"])
    errors = int(findings["severity"].eq("ERROR").sum())
    warnings = int(findings["severity"].eq("WARN").sum())
    provenance_missing = [field for field in ("raw_id", "original_split", "source_revision")
                          if field not in frame or frame[field].isna().any()]
    status = "BLOCKED" if errors or frame.empty else "WARN" if warnings or missing_sources or provenance_missing else "PASS"
    summary = {
        "audit_version": AUDIT_VERSION, "normalizer_version": NORMALIZER_VERSION,
        "audited_at_utc": datetime.now(timezone.utc).isoformat(), "pandas_version": pd.__version__,
        "python_version": sys.version.split()[0],
        "audit_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "input_path": str(input_path), "input_sha256": hashlib.sha256(payload).hexdigest(),
        "physical_lines": len(lines), "nonblank_lines": sum(bool(line.strip()) for line in lines),
        "invalid_records": sum(issue["code"] == "invalid_json_record" for issue in issues),
        "rows_input": len(frame), "rows_modified": 0, "rows_removed": 0, "clean_rows_certified": None,
        "status": status, "semantic_gold_verified": False,
        "error_findings": errors, "warning_findings": warnings,
        "rows_with_findings": int(findings.loc[findings["line"].gt(0), "line"].nunique()),
        "file_level_findings": int(findings["line"].eq(0).sum()),
        "finding_counts": {code: int(count) for code, count in findings["code"].value_counts().sort_index().items()},
        "source_counts": {key: int(value) for key, value in source_counts.items()},
        "expected_sources": list(expected_sources),
        "split_counts": {key: int(value) for key, value in split_counts.items()},
        "source_split_counts": source_split, "missing_expected_sources": missing_sources,
        "missing_provenance_columns_or_values": provenance_missing,
        "normalized_duplicate_groups": len(duplicate_groups),
        "normalized_duplicate_extra_rows": sum(len(group["members"]) - 1 for group in duplicate_groups),
        "cross_split_duplicate_groups": sum(group["cross_split"] for group in duplicate_groups),
        "conflicting_gold_groups": sum(group["gold_conflict"] for group in duplicate_groups),
        "sample_seed": seed, "sample_per_source": sample_per_source, "sample_source_order": source_order,
        "sample_rows": len(sample_rows), "sample_review_status": "not_reviewed",
        "limitations": ["Không tự xác minh tính đúng toán học của gold/lời giải.",
                        "Nhóm trùng là ứng viên theo khóa bảo thủ; không dò hết paraphrase/hoán vị lựa chọn.",
                        "Không tự sửa/loại/quarantine hay chứng nhận số câu sạch.",
                        "Thiếu provenance trong cột chưa chứng minh không có sidecar manifest; cần xác minh nguồn."],
    }
    after = hashlib.sha256(input_path.read_bytes()).hexdigest()
    if after != summary["input_sha256"]:
        raise RuntimeError("Dataset thay đổi trong khi audit; không dùng kết quả này")
    summary["input_sha256_after"] = after
    return AuditResult(summary, frame, findings, duplicate_groups, review_sample)


def render_markdown(result: AuditResult) -> str:
    s = result.summary
    def cell(value):
        return html.escape(str(value)).replace("|", "\\|").replace("\n", " ").replace("`", "'")
    rows = ["| Nguồn | Train | Val | Test | Khác | Tổng |", "|---|---:|---:|---:|---:|---:|"]
    for source, counts in s["source_split_counts"].items():
        values = [counts.get(split, 0) for split in ("train", "val", "test")]
        other = sum(count for split, count in counts.items() if split not in {"train", "val", "test"})
        rows.append(f"| {cell(source)} | " + " | ".join(map(str, [*values, other, sum(counts.values())])) + " |")
    checks = "\n".join(f"| {code} | {count} |" for code, count in s["finding_counts"].items()) or "| Không phát hiện | 0 |"
    examples = "\n".join("| " + " | ".join(cell(row[field]) for field in
                         ("line", "id", "severity", "code")) + " |"
                         for row in result.findings.head(20).to_dict("records")) or "| — | — | — | Không phát hiện |"
    return f"""# Báo cáo audit tự động bằng pandas

**Trạng thái: {s['status']}**, chỉ áp dụng cho các quy tắc tự động. Không chứng nhận gold đúng toán học hay dataset đã sạch.

- Mục tiêu: kiểm cấu trúc, ứng viên trùng, leakage, gold khác nhau trong nhóm và chuẩn bị mẫu review.
- Thời gian UTC: `{s['audited_at_utc']}`; audit `{AUDIT_VERSION}`; pandas `{s['pandas_version']}`; Python `{s['python_version']}`.
- SHA-256 script audit: `{s['audit_script_sha256']}`.
- Run-id: `{s.get('run_id', 'chưa gán')}`; ngày báo cáo: `{s.get('report_date', 'chưa gán')}` (Asia/Ho_Chi_Minh).
- Input: `{s['input_path']}`; SHA-256 trước/sau: `{s['input_sha256']}`.
- Dòng không rỗng: **{s['nonblank_lines']}**; JSON object đọc được: **{s['rows_input']}**; dòng hỏng: **{s['invalid_records']}**.
- Số dòng sửa/loại: **0/0**. Số câu sạch: **chưa xác minh**.
- Normalizer: `{NORMALIZER_VERSION}`; giữ hoa/thường, số, toán tử và số mũ Unicode.

## Phân bố

{chr(10).join(rows)}

## Findings

**{s['error_findings']} ERROR + {s['warning_findings']} WARN**, trên **{s['rows_with_findings']} dòng**. Một dòng có thể có nhiều findings.
Findings cấp file (line 0): **{s['file_level_findings']}**, không tính thành dòng dữ liệu.

| Quy tắc | Số findings |
|---|---:|
{checks}

- Nhóm trùng: **{s['normalized_duplicate_groups']}**, dòng dư: **{s['normalized_duplicate_extra_rows']}**.
- Nhóm xuyên split: **{s['cross_split_duplicate_groups']}**; nhóm gold khác nhau: **{s['conflicting_gold_groups']}**.
- Nguồn kỳ vọng chưa có: `{', '.join(s['missing_expected_sources']) or 'không'}`.
- Cột/giá trị provenance thiếu: `{', '.join(s['missing_provenance_columns_or_values']) or 'không'}`; chưa xác minh sidecar/license.

Chi tiết theo ID/dòng trong `findings.jsonl` và `duplicate_groups.jsonl` tại `{s.get('artifacts_dir', 'thư mục artifact của lần chạy')}`.

### Tối đa 20 findings đầu tiên

| Dòng | ID | Mức | Quy tắc |
|---:|---|---|---|
{examples}

## Mẫu rà soát và giới hạn

Đã chọn **{s['sample_rows']}** mẫu, tối đa **{s['sample_per_source']}** mỗi nguồn, seed **{s['sample_seed']}**. Tất cả được đánh dấu **not_reviewed**; việc chọn mẫu không phải đã kiểm nội dung. Không suy tỉ lệ lỗi dân số từ số findings tự động.

Mẫu trong `review_sample.jsonl`. Notebook hiển thị bảng, biểu đồ và ID để đối chiếu. Các lỗi ngữ nghĩa cần rà soát có bằng chứng; audit không tự sửa đáp án, không dò hết paraphrase và không chứng nhận đủ dữ liệu để train router.

## Bước tiếp theo

Xác minh các ERROR/nhóm trùng, nguồn/provenance và gold; ghi quyết định sửa/loại trước khi build/chia lại split. Chưa tải nguồn, dịch MATH, gọi model hoặc tạo nhãn trong lệnh audit.
"""


def write_reports(result: AuditResult, output_dir: str | Path, *, report_path=None) -> dict[str, Path]:
    output_dir = Path(output_dir).resolve()
    targets = {name: output_dir / name for name in
               ("summary.json", "findings.jsonl", "duplicate_groups.jsonl", "review_sample.jsonl")}
    targets["report.md"] = Path(report_path).resolve() if report_path else output_dir / "report.md"
    resolved = [target.resolve() for target in targets.values()]
    source = Path(result.summary["input_path"]).resolve()
    if (source in resolved or len(set(resolved)) != len(resolved)
            or any(target.exists() and target.samefile(source) for target in resolved)):
        raise ValueError("Đường dẫn báo cáo trùng dataset đầu vào hoặc trùng nhau")
    if hashlib.sha256(source.read_bytes()).hexdigest() != result.summary["input_sha256"]:
        raise RuntimeError("Dataset đã đổi sau audit; cần chạy lại")
    result.summary.update(artifacts_dir=str(output_dir), report_path=str(targets["report.md"]))
    for target in targets.values():
        target.parent.mkdir(parents=True, exist_ok=True)
    targets["summary.json"].write_text(json.dumps(result.summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result.findings.to_json(targets["findings.jsonl"], orient="records", lines=True, force_ascii=False)
    targets["duplicate_groups.jsonl"].write_text("".join(json.dumps(group, ensure_ascii=False) + "\n"
                                                     for group in result.duplicate_groups), encoding="utf-8")
    result.review_sample.to_json(targets["review_sample.jsonl"], orient="records", lines=True, force_ascii=False)
    targets["report.md"].write_text(render_markdown(result), encoding="utf-8")
    return targets


def main(argv=None) -> int:
    cfg = data_cfg()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default=cfg["paths"]["processed"])
    parser.add_argument("--output-dir", default=None, help="Mặc định tạo artifact mới theo ngày/giờ")
    parser.add_argument("--report", default=None, help="Mặc định docs/YYYY-MM-DD/reports/HHMMSS-ffffff-data-audit.md")
    parser.add_argument("--seed", type=int, default=20261129)
    parser.add_argument("--sample-per-source", type=int, default=10)
    args = parser.parse_args(argv)
    try:
        result = audit_dataset(path(args.data), expected_sources=tuple(cfg["sources"]),
                               seed=args.seed, sample_per_source=args.sample_per_source)
        result.summary["command"] = ["python", "-m", "scripts.audit_dataset", *(argv if argv is not None else sys.argv[1:])]
        git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=path("."), capture_output=True, text=True)
        result.summary["code_commit"] = git.stdout.strip() if git.returncode == 0 else None
        run = new_report_run("data-audit")
        output_dir = path(args.output_dir) if args.output_dir else run.artifact_dir
        report = path(args.report) if args.report else (None if args.output_dir else run.report_path)
        result.summary.update(run_id=run.run_id, report_date=run.date, report_timezone="Asia/Ho_Chi_Minh")
        targets = write_reports(result, output_dir, report_path=report)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Audit không hoàn tất: {error}")
        return 1
    s = result.summary
    print(f"{s['status']} | rows={s['rows_input']} | invalid_json={s['invalid_records']} | "
          f"duplicate_groups={s['normalized_duplicate_groups']} | cross_split={s['cross_split_duplicate_groups']} | "
          f"gold_conflicts={s['conflicting_gold_groups']}")
    print(f"Dataset giữ nguyên SHA-256: {s['input_sha256']}")
    print(f"Báo cáo: {targets['report.md']}")
    return 2 if s["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
