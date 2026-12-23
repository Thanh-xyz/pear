import hashlib
import json
from pathlib import Path

import pytest

from scripts.check_slide_timing import check_text, main


def fixture(count=16):
    def clock(seconds):
        return f'{seconds // 60:02}:{seconds % 60:02}'
    return ('**Kịch bản · ' + str(count) + ' slide · ' + str(count) + ' phút**\n'
            '## Phân bổ thời gian\n'
            '| Slide | Tên slide | Thời lượng | Đồng hồ | Mục tiêu truyền đạt | Hình hoặc bảng cần chèn |\n'
            '|---:|---|---:|---|---|---|\n'
            + ''.join(f'| {i} | S{i} | 01:00 | {clock((i-1)*60)}–{clock(i*60)} | M | H |\n'
                      for i in range(1, count + 1))
            + f'| | **Tổng** | **{count:02}:00** | **{count*60} giây** | M | H |\n'
            '## Other\n| unrelated | table |\n')


def codes(text):
    return {e['code'] for e in check_text(text)['errors']}


@pytest.mark.parametrize('count', [15, 16, 18])
def test_valid_fixture(count):
    result = check_text(fixture(count))
    assert result['status'] == 'PASS_PLANNED_TIMING'
    assert result['slide_count'] == count
    assert result['duration_seconds'] == count * 60


@pytest.mark.parametrize(('old', 'new', 'code'), [
    ('| 2 |', '| 1 |', 'slide_ids_not_unique'),
    ('| 2 |', '| 17 |', 'slide_ids_not_consecutive'),
    ('| 2 |', '| x |', 'invalid_slide_id'),
    ('| 01:00 |', '| 00:60 |', 'invalid_duration'),
    ('| 01:00 |', '| 1:00 |', 'invalid_duration'),
    ('| 01:00 |', '| 00:00 |', 'nonpositive_duration'),
    ('| 01:00 |', '| 00:30 |', 'duration_interval_mismatch'),
    ('00:00–01:00', '00:01–01:00', 'clock_not_zero'),
    ('01:00–02:00', '01:01–02:01', 'gap'),
    ('01:00–02:00', '00:59–01:59', 'overlap'),
    ('01:00–02:00', '02:00–01:00', 'nonpositive_interval'),
    ('01:00–02:00', '01:60–02:00', 'invalid_clock'),
    ('**16:00**', '**15:59**', 'total_mismatch'),
    ('**960 giây**', '**959 giây**', 'total_mismatch'),
    ('**960 giây**', '**960 seconds**', 'invalid_total_seconds'),
    ('**16:00**', '**16:60**', 'invalid_total_duration'),
    ('16 phút', '15 phút', 'budget_exceeded'),
    ('16 phút', '17 phút', 'total_budget_mismatch'),
    ('16 slide', '17 slide', 'declared_slide_count_mismatch'),
    ('16 phút', 'unknown phút', 'budget_declaration_count'),
    ('## Phân bổ thời gian', '## Timing', 'timing_section_count'),
    ('| Đồng hồ |', '| Clock |', 'invalid_table_header'),
    ('|---:|', '|--:|', 'invalid_table_separator'),
    ('| 2 | S2 |', '| 2 | S2 | extra |', 'invalid_row_shape'),
])
def test_independent_mutations(old, new, code):
    text = fixture()
    assert old in text
    assert code in codes(text.replace(old, new, 1))


@pytest.mark.parametrize('count', [14, 19])
def test_slide_count_bounds(count):
    assert 'slide_count_out_of_range' in codes(fixture(count))


def test_total_required_unique_and_last():
    text = fixture()
    total = next(line for line in text.splitlines(True) if '**Tổng**' in line)
    assert 'total_row_count' in codes(text.replace(total, ''))
    assert 'total_row_count' in codes(text.replace(total, total * 2))
    assert 'slide_after_total' in codes(text.replace(total, '').replace('| 1 |', total + '| 1 |'))
    assert 'total_has_slide_id' in codes(text.replace('| | **Tổng**', '| 17 | **Tổng**'))


def test_no_hardcoded_total_or_ignored_rows():
    text = fixture()
    assert 'total_mismatch' in codes(text.replace('| 01:00 |', '| 01:01 |', 1))
    assert 'unexpected_section_content' in codes(text.replace('| 2 |', 'BROKEN | 2 |'))
    assert 'timing_section_count' in codes(text + '\n## Phân bổ thời gian\n')
    assert 'timing_section_count' in codes('```md\n' + text + '```\n')
    assert 'unclosed_fence' in codes(text + '\n```')
    assert 'missing_timing_table' in codes('## Phân bổ thời gian\n')


def test_current_outline():
    path = Path(__file__).resolve().parents[1] / 'report/slides_outline.md'
    data = path.read_bytes()
    result = check_text(data.decode())
    assert result['status'] == 'PASS_PLANNED_TIMING', result['errors']
    if hashlib.sha256(data).hexdigest() == '548d85ecf9c5a7ed31ebb2f8fde872fbad16564f6208f2bd5d53cc9fff6f8d14':
        assert (result['slide_count'], result['duration_seconds'], result['budget_seconds']) == (16, 900, 900)


def test_main_read_only_and_exit_codes(tmp_path, capsys):
    path = tmp_path / 'outline.md'
    data = fixture().encode()
    path.write_bytes(data)
    assert main([str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['sha256'] == hashlib.sha256(data).hexdigest()
    assert result['scope'] == 'planned_timing_only'
    assert path.read_bytes() == data
    path.write_text(fixture().replace('16 phút', '15 phút'))
    assert main([str(path)]) == 1
    assert json.loads(capsys.readouterr().out)['status'] == 'FAIL'
    assert main([str(tmp_path / 'missing.md')]) == 1
    assert json.loads(capsys.readouterr().out)['errors'][0]['code'] == 'input_unreadable'
    path.write_bytes(b'\xff')
    assert main([str(path)]) == 1
    assert json.loads(capsys.readouterr().out)['status'] == 'FAIL'
