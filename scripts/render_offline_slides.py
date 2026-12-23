"""Render the current 16-slide outline as escaped, dependency-free local HTML.

This deliberately small renderer is not a general Markdown implementation.
It never resolves links, loads images, executes diagrams, or fills placeholders.
"""

import argparse
from dataclasses import dataclass
from html import escape
from pathlib import Path
import re


CONTENT = '**Nội dung trên slide**'
VISUAL = '**Trực quan/Biểu đồ**'
NOTES = '**Ghi chú người nói (Speaker Notes)**'
HEADING = re.compile(r'^### Slide ([1-9][0-9]*) — (.+)$')
FENCE = re.compile(r'^\s{0,3}(`{3,}|~{3,})')


@dataclass(frozen=True)
class Slide:
    number: int
    title: str
    content: str
    visual: str
    notes: str


def _outside_fences(lines):
    """Yield whether each line is structural, rejecting unterminated fences."""
    fence = None
    for line in lines:
        match = FENCE.match(line)
        if match:
            token = match[1]
            if fence is None:
                fence = token
            elif (token[0] == fence[0] and len(token) >= len(fence)
                  and not line[match.end():].strip()):
                fence = None
            yield False
        else:
            yield fence is None
    if fence is not None:
        raise ValueError('Unclosed fenced block')


def parse_outline(text):
    """Require slides 1–16, in order, each with the three known subsections."""
    lines = text.splitlines()
    structural = list(_outside_fences(lines))
    starts = [(i, HEADING.fullmatch(line)) for i, line in enumerate(lines)
              if structural[i] and HEADING.fullmatch(line)]
    if [int(match[1]) for _, match in starts] != list(range(1, 17)):
        raise ValueError('Expected exactly 16 ordered slides numbered 1–16')
    slides = []
    for index, (start, match) in enumerate(starts):
        end = starts[index + 1][0] if index + 1 < len(starts) else len(lines)
        # The contingency plan / Q&A appendix is not slide 16 speaker notes.
        end = next((i for i in range(start + 1, end)
                    if structural[i] and re.match(r'^#{1,2}\s', lines[i])), end)
        markers = [(i, lines[i]) for i in range(start + 1, end)
                   if structural[i] and lines[i] in (CONTENT, VISUAL, NOTES)]
        if [label for _, label in markers] != [CONTENT, VISUAL, NOTES]:
            raise ValueError(f'Slide {match[1]} requires content, visual, notes in order')
        if any(line.strip() for line in lines[start + 1:markers[0][0]]):
            raise ValueError(f'Unclassified text in slide {match[1]}')
        parts = []
        for part, (position, _) in enumerate(markers):
            stop = markers[part + 1][0] if part < 2 else end
            value = '\n'.join(lines[position + 1:stop]).strip()
            if not value:
                raise ValueError(f'Empty subsection in slide {match[1]}')
            parts.append(value)
        slides.append(Slide(int(match[1]), match[2], *parts))
    return '\n'.join(lines[:starts[0][0]]).strip(), slides


def _table_cells(line):
    """Tokenize the supported, outer-pipe table syntax without changing text.

    A pipe is a delimiter only outside a matched backtick code span and after
    an even number of consecutive backslashes (including zero). Odd runs escape
    the pipe. Backtick spans close with an exactly equal-length run; an escaped
    opener is literal. Unmatched openers or non-delimiting outer pipes return
    None so the whole candidate table can fall back to escaped literal text.
    Backslashes, backticks and math are retained verbatim, not Markdown-decoded.
    """
    line = line.strip()
    delimiters = []
    i, backslashes = 0, 0
    while i < len(line):
        char = line[i]
        if char == '`' and backslashes % 2 == 0:
            end = i + 1
            while end < len(line) and line[end] == '`':
                end += 1
            closing = re.search(r'(?<!`)`{' + str(end - i) + r'}(?!`)', line[end:])
            if closing is None:
                return None
            i = end + closing.end()
            backslashes = 0
            continue
        if char == '|' and backslashes % 2 == 0:
            delimiters.append(i)
        backslashes = backslashes + 1 if char == '\\' else 0
        i += 1
    if len(delimiters) < 2 or delimiters[0] != 0 or delimiters[-1] != len(line) - 1:
        return None
    return [line[start + 1:stop].strip()
            for start, stop in zip(delimiters, delimiters[1:])]


def render_blocks(text):
    """Keep literal Markdown/math; render simple pipe tables accessibly.

    Input is always escaped, even inside code fences and table cells. Markdown
    links/images stay literal text, so arbitrary input cannot load resources.
    Each contiguous outer-pipe block is atomic: only a header, valid separator
    and uniformly sized rows become a table. Any malformed row keeps the entire
    block literal, with no dropped cells, padding or partial table rendering.
    """
    lines = text.splitlines()
    structural = list(_outside_fences(lines))
    output, pending = [], []

    def flush():
        if pending:
            output.append('<pre class="literal">' + escape('\n'.join(pending)) + '</pre>')
            pending.clear()

    def is_row(i):
        return (i < len(lines) and structural[i]
                and lines[i].strip().startswith('|')
                and lines[i].strip().endswith('|'))

    i = 0
    while i < len(lines):
        if is_row(i):
            end = i + 1
            while is_row(end):
                end += 1
            rows = [_table_cells(line) for line in lines[i:end]]
            valid = (len(rows) >= 2 and all(row is not None for row in rows)
                     and all(len(row) == len(rows[0]) for row in rows)
                     and all(re.fullmatch(r':?-{3,}:?', cell) for cell in rows[1]))
            if not valid:
                pending.extend(lines[i:end])
                i = end
                continue
            flush()
            output.append('<div class="table-wrap"><table><thead><tr>')
            output.extend('<th scope="col">' + escape(cell) + '</th>'
                          for cell in rows[0])
            output.append('</tr></thead><tbody>')
            for row in rows[2:]:
                output.append('<tr>' + ''.join('<td>' + escape(cell) + '</td>'
                                               for cell in row) + '</tr>')
            i = end
            output.append('</tbody></table></div>')
        else:
            pending.append(lines[i])
            i += 1
    flush()
    return '\n'.join(output)


STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #17202a; }
body { margin: auto; max-width: 76rem; padding: 1rem; background: #eef1f4; }
a { color: #174a86; } nav { line-height: 2; } nav a { margin-right: 1rem; }
.slide { background: white; padding: 2rem; margin: 2rem 0; border: 1px solid #9ba6b2; }
h2 { line-height: 1.35; } .literal { white-space: pre-wrap; overflow-wrap: anywhere;
font: inherit; line-height: 1.65; } .visual-guide, .speaker-notes, .source-context {
background: #f4f6f8; border-left: 4px solid #65788a; padding: 1rem; margin-top: 1rem; }
.speaker-notes { border-color: #905400; } summary { cursor: pointer; font-weight: bold; }
.table-wrap { overflow-x: auto; } table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #9ba6b2; padding: .5rem; text-align: left; }
@media print {
body { max-width: none; padding: 0; background: white; } nav, .source-context,
.speaker-notes, .visual-guide { display: none; }
.slide { break-before: page; page-break-before: always; border: 0; margin: 0; padding: 0; }
.slide:first-of-type { break-before: auto; page-break-before: auto; }
.table-wrap { overflow: visible; } h2 { break-after: avoid; }
}
"""


def render_outline(text):
    context, slides = parse_outline(text)
    parts = ['<!doctype html><html lang="vi"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" '
             'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">',
             '<title>Outline slide — bản xem offline</title>',
             '<style>' + STYLE + '</style></head><body>',
             '<header id="top"><h1>Outline slide — bản xem offline</h1>',
             '<p>Bản xem nội dung có sẵn; không phải slide nộp bài đã nghiệm thu.</p></header>',
             '<nav aria-label="Đi tới slide">']
    parts.extend(f'<a href="#slide-{slide.number}">Slide {slide.number}</a>' for slide in slides)
    parts.append('</nav><details class="source-context"><summary>Ngữ cảnh và cảnh báo nguồn</summary>')
    parts.append(render_blocks(context) + '</details><main>')
    for slide in slides:
        parts.extend([
            f'<section class="slide" id="slide-{slide.number}" aria-labelledby="title-{slide.number}">',
            f'<h2 id="title-{slide.number}">Slide {slide.number} — {escape(slide.title)}</h2>',
            '<div class="slide-content"><h3>Nội dung trên slide</h3>',
            render_blocks(slide.content), '</div>',
            '<aside class="visual-guide"><h3>Chỉ dẫn trực quan từ outline (chưa dựng hình)</h3>',
            render_blocks(slide.visual), '</aside>',
            '<details class="speaker-notes"><summary>Ghi chú người nói (Speaker Notes) — không phải kết quả trên slide</summary>',
            render_blocks(slide.notes), '</details>',
            '<nav aria-label="Điều hướng slide">',
            f'<a href="#slide-{max(1, slide.number - 1)}">Trước</a>',
            '<a href="#top">Mục lục</a>',
            f'<a href="#slide-{min(16, slide.number + 1)}">Sau</a>',
            '</nav></section>',
        ])
    parts.append('</main></body></html>')
    return '\n'.join(parts) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outline', type=Path, default=Path('report/slides_outline.md'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.outline.resolve() == args.output.resolve():
        parser.error('Output must not overwrite the source outline')
    try:
        html = render_outline(args.outline.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding='utf-8')
    print(f'Rendered 16 slides → {args.output}')


if __name__ == '__main__':
    main()
