"""Render the existing synthetic tour to a standalone static HTML replay."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


NOTICE = ("SYNTHETIC — Replay tĩnh bằng dữ liệu giả lập, không phải API live, "
          "video đã quay hay bằng chứng chất lượng toán/routing. "
          "Cost/latency nhà cung cấp: unknown; difficulty là metadata biên tập.")
CSS = """
body { max-width: 65rem; margin: 2rem auto; padding: 0 1rem;
       font: 1rem/1.6 system-ui, sans-serif; color: #17202a; background: #fff; }
.notice { border: 3px solid #795000; padding: 1rem; background: #fff5d6; }
article { border: 1px solid #687583; border-radius: .4rem; padding: 1rem; margin: 1rem 0; }
dl { display: grid; grid-template-columns: 12rem 1fr; gap: .2rem 1rem; }
dt { font-weight: bold; } dd { margin: 0; overflow-wrap: anywhere; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font: inherit; }
a { color: #174d80; } a:focus { outline: 3px solid #795000; }
@media (max-width: 35rem) { dl { grid-template-columns: 1fr; } }
@media print {
  body { max-width: none; margin: 0; color: #000; background: #fff; }
  article { break-inside: auto; }
  h2, h3, h4 { break-after: avoid; }
  pre, dd { white-space: pre-wrap; overflow-wrap: anywhere; }
  dl { display: block; } dd { margin-bottom: .5rem; }
  section + section { break-before: page; }
}
"""


def text(value) -> str:
    """Every dynamic value is plain text, never HTML or Markdown."""
    return escape("unknown" if value is None else str(value), quote=True)


def build_transcripts(mode: str = "both") -> list[dict]:
    from examples.demo_tour_offline import run_tour

    if mode not in ("full", "hint", "both"):
        raise ValueError("mode must be full, hint or both")
    modes = ("full", "hint") if mode == "both" else (mode,)
    return [run_tour(item, include_public=True) for item in modes]


def render_html(transcripts: list[dict]) -> str:
    """Render public answer fields only; never traverse or serialize traces."""
    parts = ['<!doctype html><html lang="vi"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             '<title>SYNTHETIC — Offline demo replay</title>',
             f'<style>{CSS}</style></head><body>',
             '<a href="#main-content">Đến nội dung chính</a>',
             '<h1 id="top">Offline demo replay</h1>', f'<p class="notice">{text(NOTICE)}</p>',
             '<nav id="toc" aria-labelledby="toc-heading"><h2 id="toc-heading">Mục lục</h2><ol>']
    # Positional IDs never depend on untrusted or repeated question/mode IDs.
    for mode_index, transcript in enumerate(transcripts, 1):
        parts.append(f'<li><a href="#mode-{mode_index}">Mode: {text(transcript["mode"])}</a><ol>')
        for index, turn in enumerate(transcript["turns"], 1):
            parts.append(f'<li><a href="#turn-{mode_index}-{index}">'
                         f'Lượt {index} · ID {text(turn["id"])}</a></li>')
        parts.append('</ol></li>')
    parts.append('</ol></nav><main id="main-content" tabindex="-1">')
    for mode_index, transcript in enumerate(transcripts, 1):
        parts.append(f'<section id="mode-{mode_index}" aria-labelledby="mode-heading-{mode_index}">'
                     f'<h2 id="mode-heading-{mode_index}">Mode: {text(transcript["mode"])}</h2>')
        parts.append(f'<p>{text(transcript["notice"])}</p>')
        parts.append('<p><a href="#toc">Quay lại mục lục</a> · <a href="#top">Về đầu trang</a></p>')
        for index, turn in enumerate(transcript["turns"], 1):
            parts.append(f'<article id="turn-{mode_index}-{index}"><h3>Lượt {index} · ID {text(turn["id"])}</h3><dl>')
            fields = (("mode", turn["mode"]), ("tier", turn["tier"]),
                      ("cached", turn["cached"]), ("cost_usd", turn["cost_usd"]),
                      ("latency_ms", turn["latency_ms"]),
                      ("synthetic_difficulty", turn["synthetic_difficulty"]),
                      ("question_sha256", turn["question_sha256"]))
            for label, value in fields:
                parts.append(f'<dt>{label}</dt><dd>{text(value)}</dd>')
            parts.append('</dl><h4>Câu hỏi</h4><pre>' + text(turn["question"]) + '</pre>')
            parts.append('<h4>Phản hồi công khai</h4><pre>' + text(turn["answer"]) + '</pre>')
            parts.append('<p><a href="#toc">Quay lại mục lục</a> · <a href="#top">Về đầu trang</a></p></article>')
        parts.append('</section>')
    parts.append('</main></body></html>\n')
    return "".join(parts)


def write_replay(output: Path | str, *, mode: str = "both") -> Path:
    """Write exactly the explicit output; exclusive creation prevents overwrite."""
    output = Path(output)
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite: {output}")
    html = render_html(build_transcripts(mode))
    with output.open("x", encoding="utf-8") as stream:
        stream.write(html)
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("full", "hint", "both"), default="both")
    args = parser.parse_args(argv)
    try:
        output = write_replay(args.output, mode=args.mode)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
