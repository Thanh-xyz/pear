"""Render only the existing post-slide-16 appendix as self-contained HTML.

Source Markdown stays literal: no links, images, commands or math are executed.
This separate renderer does not import or modify the presentation renderer.
"""

import argparse
from html import escape
import os
from pathlib import Path
import re
import tempfile


DEMO = 'Phương án dự phòng Demo (Demo Contingency Plan)'
QUESTIONS = 'Bộ 10 câu hỏi phản biện & hướng trả lời chuẩn khoa học'
CHECKLIST = 'Checklist kiểm tra 10 phút trước giờ thuyết trình'
SLIDE = re.compile(r'^### Slide ([1-9][0-9]*) — .+$')
MARKERS = ('**Nội dung trên slide**', '**Trực quan/Biểu đồ**',
           '**Ghi chú người nói (Speaker Notes)**')
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})')


def parse_appendix(text):
    """Fail closed on missing, duplicate, reordered or unclassified sections."""
    lines = text.splitlines()
    structural = []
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
            structural.append(False)
        else:
            structural.append(fence is None)
    if fence is not None:
        raise ValueError('Unclosed fenced block')

    slides = [(i, SLIDE.fullmatch(line)) for i, line in enumerate(lines)
              if structural[i] and SLIDE.fullmatch(line)]
    if [int(m[1]) for _, m in slides] != list(range(1, 17)):
        raise ValueError('Expected exactly 16 ordered slides')
    tops = [(i, line[3:]) for i, line in enumerate(lines)
            if structural[i] and line.startswith('## ') and i > slides[-1][0]]
    if [title for _, title in tops] != [DEMO, QUESTIONS]:
        raise ValueError('Expected demo contingency then ten-question appendix')
    start = tops[0][0]
    # The boundary is a top-level appendix heading, never a speaker-note marker.
    for n, (position, _) in enumerate(slides):
        end = slides[n + 1][0] if n < 15 else start
        markers = [lines[i] for i in range(position + 1, end)
                   if structural[i] and lines[i] in MARKERS]
        if markers != list(MARKERS):
            raise ValueError('Missing or ambiguous slide subsections')

    headings = []
    for i in range(start, len(lines)):
        if not structural[i]:
            continue
        if lines[i] in MARKERS:
            raise ValueError('Slide subsection found inside appendix')
        if re.match(r'^#{1,6}\s', lines[i]):
            match = re.fullmatch(r'(#{2,3}) (.+)', lines[i])
            if not match:
                raise ValueError('Unsupported appendix heading')
            headings.append((i, len(match[1]), match[2]))
    expected = [(2, DEMO), (3, CHECKLIST), (2, QUESTIONS)]
    if [(level, title) for _, level, title in headings[:3]] != expected:
        raise ValueError('Missing or ambiguous contingency checklist')
    questions = headings[3:]
    if (len(questions) != 10 or any(level != 3 or not re.match(
            rf'^{number}\. \S', title)
            for number, (_, level, title) in enumerate(questions, 1))):
        raise ValueError('Expected ten ordered question headings')
    sections = []
    for index, (position, level, title) in enumerate(headings):
        end = headings[index + 1][0] if index + 1 < len(headings) else len(lines)
        body = '\n'.join(lines[position + 1:end])
        if not body.strip() and title != QUESTIONS:
            raise ValueError('Empty appendix section')
        sections.append((level, title, body))
    return sections


def render_appendix(text):
    sections = parse_appendix(text)
    parts = ['<!doctype html><html lang="vi"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
             'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
             '<title>Phụ lục slide — offline</title>',
             '<style>body{max-width:75rem;margin:2rem auto;padding:1rem;'
             'font-family:system-ui;line-height:1.6}pre{white-space:pre-wrap;'
             'overflow-wrap:anywhere;font:inherit}a{color:#174b8b}'
             'section{border-top:1px solid #888;padding:1rem 0}'
             'a:focus-visible{outline:3px solid #174b8b}</style></head><body>',
             '<header id="top"><h1>Phụ lục slide — bản xem offline</h1>',
             '<p>Nguyên văn phụ lục nguồn; không phải demo live, video, PDF/PPTX '
             'hay xác nhận rehearsal. Markdown và công thức giữ dạng literal.</p></header>',
             '<nav aria-label="Mục lục phụ lục"><ul>']
    for index, (_, title, _) in enumerate(sections, 1):
        parts.append(f'<li><a href="#appendix-{index}">{escape(title)}</a></li>')
    parts.append('</ul></nav><main>')
    for index, (level, title, body) in enumerate(sections, 1):
        parts.extend([f'<section id="appendix-{index}" aria-labelledby="title-{index}">',
                      f'<h{level} id="title-{index}">{escape(title)}</h{level}>',
                      '<pre>' + escape(body) + '</pre>',
                      '<a href="#top">Mục lục</a></section>'])
    parts.append('</main></body></html>')
    return '\n'.join(parts) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outline', type=Path, default=Path('report/slides_outline.md'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    temporary = None
    try:
        if (args.outline.resolve() == args.output.resolve()
                or (args.output.exists() and args.outline.samefile(args.output))):
            raise ValueError('Output must not overwrite the source outline')
        html = render_appendix(args.outline.read_text(encoding='utf-8'))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=args.output.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(html)
        os.replace(temporary, args.output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(f'Rendered existing appendix → {args.output}')


if __name__ == '__main__':
    main()
