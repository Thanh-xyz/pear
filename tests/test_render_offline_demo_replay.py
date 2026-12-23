"""Static public replay safety and parity; never a quality benchmark."""
from copy import deepcopy
from html import escape
from html.parser import HTMLParser

import pytest

from scripts import render_offline_demo_replay as replay
from tests.test_demo_tour_offline import offline_only  # noqa: F401


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.articles, self.tags, self.attrs = [], [], []
        self.current = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)
        if tag == "article":
            self.current = []

    def handle_data(self, data):
        if self.current is not None:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == "article":
            self.articles.append(self.current)
            self.current = None


@pytest.mark.parametrize("mode", ["full", "hint", "both"])
def test_file_offline_public_parity(tmp_path, monkeypatch, mode):
    transcripts = replay.build_transcripts(mode)
    monkeypatch.setattr(replay, "build_transcripts", lambda selected: transcripts)
    output = tmp_path / "replay.html"
    assert replay.main(["--output", str(output), "--mode", mode]) == 0
    html = output.read_text(encoding="utf-8")
    page = Page(html)
    expected = [turn for transcript in transcripts for turn in transcript["turns"]]
    assert len(page.articles) == len(expected) == 10 * len(transcripts)
    for index, (content, turn) in enumerate(zip(page.articles, expected)):
        assert content[0] == f'Lượt {index % 10 + 1} · ID {turn["id"]}'
        for key in ("mode", "tier", "cached", "cost_usd", "latency_ms",
                    "synthetic_difficulty", "question_sha256"):
            position = content.index(key)
            assert content[position + 1] == ("unknown" if turn[key] is None else str(turn[key]))
        assert turn["question"] in content and turn["answer"] in content
    for transcript in transcripts:
        assert transcript["turns"][-1]["cached"] is True
        assert transcript["turns"][-1]["generator_calls_delta"] == 0
        if transcript["mode"] == "hint":
            assert "FIXTURE_ONLY" not in str(transcript)
    assert "SYNTHETIC" in html and "@media print" in html
    assert not {"script", "link", "iframe", "img", "video"} & set(page.tags)
    assert not any(name == "src" for name, _ in page.attrs)
    assert all(value.startswith("#") for name, value in page.attrs if name == "href")
    assert "fetch(" not in html and "@import" not in html and "url(" not in html


def test_escape_all_public_text_and_ignore_internal_trace():
    transcript = replay.build_transcripts("hint")[0]
    attack = '<script>alert("x")</script><img src=x onerror="alert(1)"> & \'Tiếng Việt\' x < 2 × 3'
    for key in ("mode", "notice"):
        transcript[key] = attack
    for turn in transcript["turns"]:
        for key in tuple(turn):
            if key != "trace":
                turn[key] = attack
        turn["trace"] = [{"solution": "PRIVATE_TRACE_MUST_NOT_APPEAR"}]
    before = deepcopy(transcript)
    html = replay.render_html([transcript])
    assert transcript == before
    assert attack not in html and escape(attack, quote=True) in html
    page = Page(html)
    assert "script" not in page.tags and "img" not in page.tags
    assert all(attack in content for content in page.articles)
    assert "PRIVATE_TRACE_MUST_NOT_APPEAR" not in html


def test_refuse_overwrite_and_require_explicit_path(tmp_path):
    output = tmp_path / "existing.html"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        replay.main(["--output", str(output)])
    assert exc.value.code == 2
    assert output.read_text() == "keep"
    with pytest.raises(SystemExit):
        replay.main([])
    assert list(tmp_path.iterdir()) == [output]


def test_invalid_mode():
    with pytest.raises(ValueError, match="mode"):
        replay.build_transcripts("live")
