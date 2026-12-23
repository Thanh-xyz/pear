"""Independent fixtures; no browser, network or JavaScript execution."""

from hashlib import sha256
import json
from pathlib import Path

import pytest

from scripts.check_offline_slide_accessibility import check_html, main
from scripts.render_offline_slides import main as render


GOOD = '''<!doctype html><html lang="vi"><head><style>
.slide { display: block; }
@media print { .slide { break-before: page; } }
</style></head><body><nav><a href="#s1">Bắt đầu</a></nav>
<section class="slide" id="s1"><h2>Độc lập</h2><p>Đọc offline.</p>
<a href="#s2" aria-label="Sau"></a></section>
<section class="slide" id="s2"><h2>Kết thúc</h2>
<a href="#s1"><span>Trước</span></a></section></body></html>'''


def codes(html):
    return {f['code'] for f in check_html(html)['findings']}


def test_independent_good_fixture():
    result = check_html(GOOD)
    assert result['verdict'] == 'PASS'
    assert result['slide_count'] == 2
    assert result['findings'] == []
    assert result['scope'] == 'structural_only'
    assert result['manual_checks']


@pytest.mark.parametrize(('old', 'new', 'code'), [
    ('id="s2"', 'id="s1"', 'duplicate_id'),
    ('href="#s2"', 'href="#absent"', 'broken_fragment'),
    ('aria-label="Sau"', '', 'unnamed_navigation'),
    ('<h2>Kết thúc</h2>', '<p>Kết thúc</p>', 'missing_heading'),
    ('@media print', '@media screen', 'missing_print_fallback'),
    ('lang="vi"', '', 'missing_language'),
    ('id="s2"', '', 'missing_slide_id'),
    ('.slide { display: block; }', '.slide { display: none; }', 'nojs_hidden_content'),
    ('<body>', '<body hidden>', 'nojs_hidden_content'),
    ('<body>', '<body style="visibility:hidden">', 'nojs_hidden_content'),
    ('aria-label="Sau"', 'aria-label="Sau" tabindex="-1"', 'keyboard_link'),
    ('break-before: page;', 'display:none;', 'print_hidden_content'),
    ('</head>', '<script src="https://invalid.example/a.js"></script></head>', 'javascript_present'),
    ('</head>', '<link rel="stylesheet" href="https://invalid.example/a.css"></head>', 'resource_dependency'),
    ('display: block;', 'background:url(https://invalid.example/bg);', 'css_resource_dependency'),
    ('display: block;', 'display: block; } .slide:not(:target) { display:none;', 'css_manual_review'),
])
def test_bad_fixtures(old, new, code):
    result = check_html(GOOD.replace(old, new))
    assert code in {f['code'] for f in result['findings']}
    assert result['verdict'] == 'WARN'
    assert all(f['line'] >= 1 and 'slide_id' in f for f in result['findings'])


def test_findings_slide_and_line():
    result = check_html(GOOD.replace('<h2>Kết thúc</h2>', ''))
    finding = next(f for f in result['findings'] if f['code'] == 'missing_heading')
    assert finding['slide_id'] == 's2'
    assert finding['line'] == 7


def test_labelledby_and_encoded_fragment():
    html = GOOD.replace('aria-label="Sau"', 'aria-labelledby="label"')
    html = html.replace('<h2>Kết thúc</h2>', '<h2 id="label">Kết thúc</h2>')
    html = html.replace('href="#s2"', 'href="#%732"')
    assert not check_html(html)['findings']
    assert 'unnamed_navigation' in codes(html.replace('id="label"', 'id="else"'))


def test_empty_heading_and_hidden_nav_name():
    assert 'missing_heading' in codes(GOOD.replace('<h2>Kết thúc</h2>', '<h2> </h2>'))
    assert 'unnamed_navigation' in codes(GOOD.replace('<span>Trước</span>', '<span hidden>Trước</span>'))


def test_cli_readonly_and_exit(tmp_path, capsys):
    path = tmp_path / 'bài trình bày.html'
    path.write_text(GOOD, encoding='utf-8')
    before = path.read_bytes()
    assert main([str(path)]) == 0
    assert json.loads(capsys.readouterr().out)['verdict'] == 'PASS'
    assert path.read_bytes() == before
    path.write_text(GOOD.replace('@media print', '@media screen'), encoding='utf-8')
    assert main([str(path)]) == 1
    assert json.loads(capsys.readouterr().out)['verdict'] == 'WARN'
    with pytest.raises(SystemExit) as error:
        main([str(tmp_path / 'missing.html')])
    assert error.value.code == 2


def test_ap331_current_outline_in_tmp_path(tmp_path, record_property):
    source = Path(__file__).resolve().parents[1] / 'report/slides_outline.md'
    before = sha256(source.read_bytes()).hexdigest()
    target = tmp_path / 'slides.html'
    render(['--outline', str(source), '--output', str(target)])
    result = check_html(target.read_text(encoding='utf-8'))
    # Preserve/report actual findings, never edit renderer or discard findings.
    record_property('AP331_structural_result', json.dumps(result, ensure_ascii=False))
    assert result['slide_count'] == 16
    assert result['verdict'] in {'PASS', 'WARN'}
    assert sha256(source.read_bytes()).hexdigest() == before
