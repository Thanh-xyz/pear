"""Read-only validator for the planned Markdown slide timing table (no inference)."""

import argparse
import hashlib
import json
from pathlib import Path
import re


def _plain(value):
    return value.replace('**', '').replace('`', '').strip()


def _seconds(value):
    if not re.fullmatch(r'[0-9]{2}:[0-5][0-9]', value):
        raise ValueError('expected mm:ss')
    minutes, seconds = map(int, value.split(':'))
    return minutes * 60 + seconds


def check_text(text):
    """Return JSON-compatible findings; unsupported/missing structures fail closed."""
    errors = []

    def error(code, line=None):
        errors.append({'code': code, 'line': line})

    # Ignore fenced examples so an example schedule cannot substitute for the real one.
    visible = []
    fence = None
    for number, raw in enumerate(text.splitlines(), 1):
        marker = re.match(r'^\s{0,3}(`{3,}|~{3,})', raw)
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            visible.append((number, raw))
    if fence is not None:
        error('unclosed_fence')
    headings = [i for i, (_, raw) in enumerate(visible)
                if re.fullmatch(r'##\s+Phân bổ thời gian\s*', raw)]
    rows = []
    budget = declared_count = None
    if len(headings) != 1:
        error('timing_section_count')
    else:
        start = headings[0]
        preamble = '\n'.join(raw for _, raw in visible[:start])
        declarations = re.findall(r'\b([0-9]+)\s+slide\s*·\s*([0-9]+)\s+phút\b', preamble)
        if len(declarations) != 1:
            error('budget_declaration_count')
        else:
            declared_count, minutes = map(int, declarations[0])
            budget = minutes * 60
            if budget <= 0:
                error('invalid_budget')
        section = []
        for number, raw in visible[start + 1:]:
            if re.match(r'^#{1,2}\s', raw):
                break
            if raw.strip():
                section.append((number, raw))
        header = ['Slide', 'Tên slide', 'Thời lượng', 'Đồng hồ',
                  'Mục tiêu truyền đạt', 'Hình hoặc bảng cần chèn']
        for index, (number, raw) in enumerate(section):
            if not raw.strip().startswith('|') or not raw.strip().endswith('|'):
                error('unexpected_section_content', number)
                continue
            cells = [_plain(v) for v in raw.strip()[1:-1].split('|')]
            if index == 0:
                if cells != header:
                    error('invalid_table_header', number)
            elif index == 1:
                if len(cells) != 6 or not all(re.fullmatch(r':?-{3,}:?', v) for v in cells):
                    error('invalid_table_separator', number)
            elif len(cells) != 6:
                error('invalid_row_shape', number)
            else:
                rows.append((number, cells))
        if len(section) < 2:
            error('missing_timing_table')

    ids, slides, totals = [], [], []
    previous_end = None
    total_seen = False
    for number, cells in rows:
        ident, title, duration, clock, _, _ = cells
        if title == 'Tổng':
            total_seen = True
            if ident:
                error('total_has_slide_id', number)
            try:
                total_duration = _seconds(duration)
            except ValueError:
                total_duration = None
                error('invalid_total_duration', number)
            match = re.fullmatch(r'([0-9]+) giây', clock)
            total_seconds = int(match[1]) if match else None
            if match is None:
                error('invalid_total_seconds', number)
            totals.append((total_duration, total_seconds))
            continue
        if total_seen:
            error('slide_after_total', number)
        if not re.fullmatch(r'[1-9][0-9]*', ident):
            error('invalid_slide_id', number)
        else:
            ids.append(int(ident))
        parsed_duration = begin = end = None
        try:
            parsed_duration = _seconds(duration)
            if parsed_duration <= 0:
                error('nonpositive_duration', number)
        except ValueError:
            error('invalid_duration', number)
        match = re.fullmatch(r'([0-9]{2}:[0-5][0-9])\s*[–—-]\s*([0-9]{2}:[0-5][0-9])', clock)
        if match is None:
            error('invalid_clock', number)
        else:
            begin, end = _seconds(match[1]), _seconds(match[2])
            if end <= begin:
                error('nonpositive_interval', number)
            if parsed_duration is not None and end - begin != parsed_duration:
                error('duration_interval_mismatch', number)
            if not slides and begin != 0:
                error('clock_not_zero', number)
            if previous_end is not None:
                if begin > previous_end:
                    error('gap', number)
                elif begin < previous_end:
                    error('overlap', number)
            previous_end = end
            if budget is not None and end > budget:
                error('budget_exceeded', number)
        slides.append({'id': ident, 'line': number, 'duration_seconds': parsed_duration,
                       'start_seconds': begin, 'end_seconds': end})
    count = len(slides)
    if not 15 <= count <= 18:
        error('slide_count_out_of_range')
    if len(ids) != count or len(set(ids)) != len(ids):
        error('slide_ids_not_unique')
    if ids != list(range(1, count + 1)):
        error('slide_ids_not_consecutive')
    if declared_count is not None and count != declared_count:
        error('declared_slide_count_mismatch')
    duration_sum = (sum(s['duration_seconds'] for s in slides)
                    if slides and all(s['duration_seconds'] is not None for s in slides) else None)
    if len(totals) != 1:
        error('total_row_count')
    else:
        total_duration, total_seconds = totals[0]
        if duration_sum is None or total_duration != duration_sum or total_seconds != duration_sum:
            error('total_mismatch')
        if budget is not None and (total_duration != budget or total_seconds != budget):
            error('total_budget_mismatch')
    if budget is not None and duration_sum is not None and duration_sum > budget:
        error('budget_exceeded')
    return {'status': 'FAIL' if errors else 'PASS_PLANNED_TIMING', 'scope': 'planned_timing_only',
            'slide_count': count, 'duration_seconds': duration_sum, 'budget_seconds': budget,
            'clock_end_seconds': previous_end, 'slides': slides, 'errors': errors}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('outline', nargs='?', default='report/slides_outline.md')
    args = parser.parse_args(argv)
    path = Path(args.outline)
    try:
        data = path.read_bytes()
        result = check_text(data.decode('utf-8'))
        result.update(path=str(path), sha256=hashlib.sha256(data).hexdigest())
    except (OSError, UnicodeError) as exc:
        result = {'status': 'FAIL', 'scope': 'planned_timing_only',
                  'errors': [{'code': 'input_unreadable', 'type': type(exc).__name__}]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['status'] == 'PASS_PLANNED_TIMING' else 1


if __name__ == '__main__':
    raise SystemExit(main())
