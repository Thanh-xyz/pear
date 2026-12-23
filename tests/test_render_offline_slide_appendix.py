"""Appendix-only extraction, inert source text and fail-before-write CLI."""

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.render_offline_slide_appendix import (
    CHECKLIST, DEMO, QUESTIONS, parse_appendix, render_appendix,
)


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/render_offline_slide_appendix.py'


@pytest.fixture
def outline():
    slides = '\n'.join(
        f'### Slide {n} — tiêu đề\n**Nội dung trên slide**\nSLIDE_ONLY\n'
        '**Trực quan/Biểu đồ**\nVISUAL_ONLY\n'
        '**Ghi chú người nói (Speaker Notes)**\nNOTES_ONLY\n'
        for n in range(1, 17))
    return (slides + f'\n---\n## {DEMO}\nsynthetic unknown [PENDING_TEST_RESULT]\n'
            '<script>alert(1)</script><img src="https://bad.invalid/a">\n'
            '[URL](javascript:alert(1)) https://bad.invalid $x < y$ √τ & ≥\n'
            f'### {CHECKLIST}\n1. Giữ nguyên tiếng Việt\n## {QUESTIONS}\n' +
            '\n'.join(f'### {n}. Câu hỏi {n}?\nTrả lời có sẵn {n}.\n'
                      for n in range(1, 11)))


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.tags, self.text = [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.text.append(data)


def test_extraction_and_inert_html(outline):
    sections = parse_appendix(outline)
    assert len(sections) == 13
    doc = Document(render_appendix(outline))
    text = ''.join(doc.text)
    for _, title, body in sections:
        assert title in text and body in text
    for excluded in ('SLIDE_ONLY', 'VISUAL_ONLY', 'NOTES_ONLY'):
        assert excluded not in text
    assert '<script>alert(1)</script>' in text
    assert '$x < y$ √τ & ≥' in text
    assert 'synthetic unknown [PENDING_TEST_RESULT]' in text
    ids = [attrs['id'] for _, attrs in doc.tags if 'id' in attrs]
    assert len(ids) == len(set(ids))
    for tag, attrs in doc.tags:
        assert tag not in {'script', 'img', 'iframe', 'link', 'object', 'embed'}
        assert 'src' not in attrs and not any(k.startswith('on') for k in attrs)
        if 'href' in attrs:
            assert attrs['href'].startswith('#')
            assert attrs['href'][1:] in ids


def cli(source, output):
    return subprocess.run([sys.executable, str(SCRIPT), '--outline', str(source),
                           '--output', str(output)], capture_output=True, text=True)


def test_cli_success(tmp_path, outline):
    source, output = tmp_path / 'source.md', tmp_path / 'new' / 'appendix.html'
    source.write_text(outline, encoding='utf-8')
    assert cli(source, output).returncode == 0
    assert output.read_text(encoding='utf-8') == render_appendix(outline)
    assert source.read_text(encoding='utf-8') == outline


@pytest.mark.parametrize('mutation', [
    lambda s: s.replace('### Slide 16 —', '### Slide 15 —'),
    lambda s: s.replace(f'## {DEMO}', '## Dự phòng khác'),
    lambda s: s + f'\n## {DEMO}\nDuplicate',
    lambda s: s.replace(f'### {CHECKLIST}', '### Checklist khác'),
    lambda s: s.replace('### 10. Câu hỏi 10?', '### 9. Câu hỏi 10?'),
    lambda s: s.replace('### 5. Câu hỏi 5?\nTrả lời có sẵn 5.', ''),
    lambda s: s + '\n**Ghi chú người nói (Speaker Notes)**',
    lambda s: s + '\n# Unknown boundary',
    lambda s: s + '\n```unclosed',
    lambda s: s.replace('Trả lời có sẵn 10.', ''),
    lambda s: s.replace('**Nội dung trên slide**', '**Missing**', 1),
])
def test_invalid_cli_preserves_output(tmp_path, outline, mutation):
    source, output = tmp_path / 'bad.md', tmp_path / 'appendix.html'
    source.write_text(mutation(outline), encoding='utf-8')
    output.write_bytes(b'existing output')
    assert cli(source, output).returncode != 0
    assert output.read_bytes() == b'existing output'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['appendix.html', 'bad.md']


@pytest.mark.parametrize('alias', ['same', 'symlink', 'hardlink'])
def test_input_alias_refused(tmp_path, outline, alias):
    source = tmp_path / 'source.md'
    source.write_text(outline, encoding='utf-8')
    output = tmp_path / 'alias.md'
    if alias == 'same':
        output = source
    elif alias == 'symlink':
        output.symlink_to(source)
    else:
        output.hardlink_to(source)
    assert cli(source, output).returncode != 0
    assert source.read_text(encoding='utf-8') == outline


def test_fenced_headings_are_literal(outline):
    outline += '\n```markdown\n## Not a real section\n### Slide 99 — literal\n```\n'
    assert len(parse_appendix(outline)) == 13
    assert '### Slide 99 — literal' in ''.join(Document(render_appendix(outline)).text)


def test_repository_source_unchanged_and_exact_appendix():
    source = ROOT / 'report/slides_outline.md'
    before = sha256(source.read_bytes()).hexdigest()
    text = source.read_text(encoding='utf-8')
    sections = parse_appendix(text)
    doc = Document(render_appendix(text))
    assert len(sections) == 13
    assert sections[0][1] == DEMO and sections[2][1] == QUESTIONS
    assert all(title in ''.join(doc.text) and body in ''.join(doc.text)
               for _, title, body in sections)
    assert sha256(source.read_bytes()).hexdigest() == before
