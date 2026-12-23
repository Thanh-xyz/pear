"""Conservative, standard-library-only Markdown print preview; never fetch resources.

Unsupported Markdown, math, citations and Mermaid remain escaped literal text.
Only headings, pipe tables, fenced code and raster images are interpreted.
"""
from __future__ import annotations

import argparse
import base64
from html import escape
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


STYLE = """
body { max-width: 76rem; margin: auto; padding: 1.5rem; font-family: sans-serif; }
.literal, pre { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
.literal { font: inherit; } .warning, .asset-warning { border: 2px solid #854700;
padding: .7rem; background: #fff4de; } table { border-collapse: collapse; width: 100%; }
th, td { border: 1px solid #555; padding: .4rem; text-align: left;
overflow-wrap: anywhere; } .table-wrap { overflow-x: auto; }
img { max-width: 100%; height: auto; } nav li { line-height: 1.6; }
@page { size: A4; margin: 16mm; }
@media print { body { max-width: none; padding: 0; font-size: 10pt; }
h1, h2, h3, h4, h5, h6 { break-after: avoid; } thead { display: table-header-group; }
tr, figure { break-inside: avoid; } .table-wrap { overflow: visible; }
.warning, .asset-warning { background: white; } }
"""
IMAGE = re.compile(r'!\[([^\]\n]*)\]\(([^\s()]*)\)')
FENCE = re.compile(r'^\s{0,3}(`{3,}|~{3,})(.*)$')
HEADING = re.compile(r'^\s{0,3}(#{1,6})\s+(.+?)\s*$')
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_IMAGE_BYTES = 32 * 1024 * 1024


def _image(alt: str, target: str, source_dir: Path, asset_root: Path,
           remaining_bytes: int) -> tuple[str, int]:
    """Resolve symlinks before opening; whitelist inert raster formats, not SVG."""
    reason = None
    data = b''
    try:
        url = urlsplit(target)
        if url.scheme or url.netloc or url.query or url.fragment or '\\' in target:
            raise ValueError('URL/đường dẫn không được phép')
        path = (source_dir / unquote(url.path)).resolve()
        if not path.is_relative_to(asset_root.resolve()):
            raise ValueError('ảnh ngoài asset root')
        if not path.is_file():
            raise ValueError('ảnh thiếu hoặc không phải file')
        if path.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError('ảnh vượt giới hạn 10 MiB')
        with path.open('rb') as stream:
            data = stream.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            raise ValueError('ảnh vượt giới hạn 10 MiB')
        if data.startswith(b'\x89PNG\r\n\x1a\n'):
            mime = 'image/png'
        elif data.startswith(b'\xff\xd8\xff'):
            mime = 'image/jpeg'
        elif data.startswith((b'GIF87a', b'GIF89a')):
            mime = 'image/gif'
        elif data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            mime = 'image/webp'
        else:
            raise ValueError('định dạng không được phép (chỉ PNG/JPEG/GIF/WebP)')
        # Charge the ASCII base64 payload actually emitted, not source file size.
        # Each occurrence emits its own payload, even for a repeated path.
        payload_bytes = 4 * ((len(data) + 2) // 3)
        if payload_bytes > remaining_bytes:
            raise ValueError('ảnh vượt ngân sách tổng payload base64 còn lại')
    except (OSError, ValueError) as exc:
        reason = str(exc)
    label = escape(f'![{alt}]({target})')
    if reason is not None:
        return f'<span class="asset-warning">{label} — {escape(reason)}</span>', 0
    payload = base64.b64encode(data).decode('ascii')
    return ((f'<img alt="{escape(alt, quote=True)}" src="data:{mime};base64,{payload}">'
             f'<span class="image-label">{label}</span>'), len(payload))


def _table_cells(line):
    """Split outer-pipe rows, retaining code/math and backslashes verbatim.

    Only unescaped pipes outside exact-length backtick spans delimit cells.
    Unsupported/unclosed spans or escaped outer pipes return None; callers
    must keep the entire candidate block escaped and literal in that case.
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


def render_report(text: str, *, source_dir: Path, asset_root: Path,
                  max_total_image_bytes: int = MAX_TOTAL_IMAGE_BYTES) -> str:
    """Return deterministic standalone HTML without modifying source or assets.

    Links/citation markers remain literal, including bibliography URLs. This
    intentionally avoids executing raw HTML or interpreting citation semantics.

    max_total_image_bytes is a nonnegative built-in int (bool is rejected).
    It bounds the sum of emitted ASCII base64 payload bytes, including repeated
    images, excluding data-URI prefixes/HTML markup. Zero disables embedding.
    Images are considered in document order; rejected images consume no budget.
    """
    if type(max_total_image_bytes) is not int or max_total_image_bytes < 0:
        raise ValueError('max_total_image_bytes phải là số nguyên không âm (không bool)')
    remaining_bytes = max_total_image_bytes

    def inline(value):
        nonlocal remaining_bytes
        # Match the same exact-length delimiters as _table_cells. Shorter
        # backtick runs inside code must never expose image syntax to _image.
        # An unmatched opener conservatively protects the remaining literal.
        parts = []
        i, start, backslashes = 0, 0, 0
        while i < len(value):
            char = value[i]
            if char == '`' and backslashes % 2 == 0:
                end = i + 1
                while end < len(value) and value[end] == '`':
                    end += 1
                closing = re.search(r'(?<!`)`{' + str(end - i) + r'}(?!`)', value[end:])
                stop = end + closing.end() if closing is not None else len(value)
                parts.append((False, value[start:i]))
                parts.append((True, value[i:stop]))
                i = start = stop
                backslashes = 0
                continue
            backslashes = backslashes + 1 if char == '\\' else 0
            i += 1
        parts.append((False, value[start:]))
        rendered = []
        for protected, part in parts:
            if protected:
                rendered.append(escape(part))
                continue
            start = 0
            for match in IMAGE.finditer(part):
                rendered.append(escape(part[start:match.start()]))
                image, used_bytes = _image(*match.groups(), source_dir, asset_root,
                                          remaining_bytes)
                rendered.append(image)
                remaining_bytes -= used_bytes
                start = match.end()
            rendered.append(escape(part[start:]))
        return ''.join(rendered)

    lines = text.splitlines()
    blocks, toc, pending = [], [], []

    def flush():
        if pending:
            blocks.append('<div class="literal">' + inline('\n'.join(pending)) + '</div>')
            pending.clear()

    def row(index):
        return index < len(lines) and lines[index].strip().startswith('|') and lines[index].strip().endswith('|')

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = FENCE.match(line)
        heading = HEADING.match(line)
        if fence:
            flush()
            marker = fence[1]
            code = []
            i += 1
            closing = re.compile(r'^\s{0,3}' + re.escape(marker[0]) + '{' + str(len(marker)) + r',}\s*$')
            while i < len(lines) and not closing.match(lines[i]):
                code.append(lines[i])
                i += 1
            blocks.append('<pre><code>' + escape('\n'.join(code)) + '</code></pre>')
        elif heading:
            flush()
            level, title = len(heading[1]), heading[2]
            anchor = f'section-{len(toc) + 1}'
            toc.append(f'<li><a href="#{anchor}">{escape(title)}</a></li>')
            blocks.append(f'<h{level} id="{anchor}">{escape(title)}</h{level}>')
        elif row(i):
            # Validate a whole contiguous candidate before emitting any table.
            # Never pad, truncate or partially render inconsistent rows.
            end = i + 1
            while row(end):
                end += 1
            rows = [_table_cells(candidate) for candidate in lines[i:end]]
            valid = (len(rows) >= 2 and all(cells is not None for cells in rows)
                     and all(len(cells) == len(rows[0]) for cells in rows)
                     and all(re.fullmatch(r':?-{3,}:?', cell) for cell in rows[1]))
            flush()
            if not valid:
                # No image interpretation or resource reads in literal fallback.
                blocks.append('<div class="literal">' + escape('\n'.join(lines[i:end])) + '</div>')
                i = end
                continue
            blocks.append('<div class="table-wrap"><table><thead><tr>' + ''.join(
                '<th scope="col">' + inline(cell) + '</th>' for cell in rows[0]) + '</tr></thead><tbody>')
            for cells in rows[2:]:
                blocks.append('<tr>' + ''.join('<td>' + inline(cell) + '</td>' for cell in cells) + '</tr>')
            i = end
            blocks.append('</tbody></table></div>')
            continue
        else:
            pending.append(line)
        i += 1
    flush()
    return '\n'.join([
        '<!doctype html><html lang="vi"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'img-src data:; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
        '<title>Báo cáo — bản rà/in thử offline</title><style>' + STYLE + '</style></head><body>',
        '<header class="warning">DRAFT — BẢN NHÁP OFFLINE. Chưa phải báo cáo nghiệm thu; '
        'HTML chỉ để rà/in thử, chưa xuất PDF hoặc kiểm hình trực quan. '
        'Giữ nguyên PENDING_VAL_RESULT / PENDING_TEST_RESULT và nhãn synthetic/diagnostic. '
        'Công thức, Mermaid, trích dẫn và cú pháp không hỗ trợ được giữ dạng văn bản.</header>',
        '<nav aria-label="Mục lục"><h2>Mục lục</h2><ol>' + ''.join(toc) + '</ol></nav>',
        '<main>' + '\n'.join(blocks) + '</main></body></html>',
    ])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path, help='New .html file; existing files are never overwritten')
    parser.add_argument('--asset-root', required=True, type=Path)
    parser.add_argument('--max-total-image-bytes', type=int, default=MAX_TOTAL_IMAGE_BYTES,
                        help='Total emitted base64 payload bytes (default: 32 MiB); 0 disables images')
    args = parser.parse_args(argv)
    try:
        if args.output.suffix.lower() != '.html':
            raise ValueError('output phải là file .html mới')
        if not args.asset_root.is_dir():
            raise ValueError('asset root phải là thư mục tồn tại')
        if args.output.resolve() == args.input.resolve() or args.output.exists():
            raise ValueError('không được ghi đè input hoặc output có sẵn')
        document = render_report(args.input.read_text(encoding='utf-8'),
                                 source_dir=args.input.resolve().parent,
                                 asset_root=args.asset_root.resolve(),
                                 max_total_image_bytes=args.max_total_image_bytes)
        with args.output.open('x', encoding='utf-8') as stream:
            stream.write(document)
    except (OSError, ValueError) as exc:
        parser.exit(2, f'Lỗi: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
