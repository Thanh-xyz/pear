"""Parse static replay markup without executing any content or using a browser."""
from collections import Counter
from copy import deepcopy
from html.parser import HTMLParser
import re

import pytest

from scripts import render_offline_demo_replay as replay
from tests.test_demo_tour_offline import offline_only  # noqa: F401


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.content = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def handle_data(self, data):
        self.content.append(data)


def fixture_transcript(mode, count=3):
    return {"mode": mode, "notice": "SYNTHETIC fixture — unknown", "turns": [
        dict(id="same", mode=mode, tier="flash", cached=False, cost_usd=None,
             latency_ms=None, synthetic_difficulty="editorial", question_sha256="abc",
             question=f"Câu hỏi {i} < 2 & tiếng Việt", answer=f"Phản hồi {i}")
        for i in range(count)
    ]}


@pytest.mark.parametrize("modes", [("full",), ("hint",), ("full", "hint"),
                                   ("full", "full"), ()])
def test_unique_resolving_fragments_and_semantic_targets(modes):
    transcripts = [fixture_transcript(mode) for mode in modes]
    before = deepcopy(transcripts)
    source = replay.render_html(transcripts)
    assert source == replay.render_html(transcripts)
    assert transcripts == before
    page = Document(source)
    ids = Counter(attrs["id"] for _, attrs in page.elements if "id" in attrs)
    assert all(count == 1 for count in ids.values())
    targets = {attrs["id"]: tag for tag, attrs in page.elements if "id" in attrs}
    links = [attrs["href"] for tag, attrs in page.elements if tag == "a"]
    assert links and all(link.startswith("#") and ids[link[1:]] == 1 for link in links)
    assert targets["main-content"] == "main" and "#main-content" in links
    assert targets["toc"] == "nav" and "#top" in links if modes else targets["toc"] == "nav"
    assert sum(tag == "article" for tag, _ in page.elements) == 3 * len(modes)
    for mode_index, transcript in enumerate(transcripts, 1):
        assert targets[f"mode-{mode_index}"] == "section"
        assert links.count(f"#mode-{mode_index}") == 1
        for turn_index, turn in enumerate(transcript["turns"], 1):
            assert targets[f"turn-{mode_index}-{turn_index}"] == "article"
            assert links.count(f"#turn-{mode_index}-{turn_index}") == 1
            assert turn["question"] in page.content and turn["answer"] in page.content
    assert links.count("#toc") == 4 * len(modes)


def test_hostile_text_is_inert_self_contained_and_not_used_as_anchor():
    attack = '</style><script src="https://evil.invalid/x">alert(1)</script>' \
             '<a href="javascript:alert(1)" onclick="bad()">& \' " Tiếng Việt</a>'
    transcript = fixture_transcript(attack)
    transcript["notice"] = attack
    for turn in transcript["turns"]:
        for key in turn:
            turn[key] = attack
        turn["trace"] = {"private": "DO_NOT_RENDER_TRACE"}
    source = replay.render_html([transcript])
    page = Document(source)
    assert attack in page.content
    assert "DO_NOT_RENDER_TRACE" not in source
    assert not {"script", "link", "img", "iframe", "object", "embed", "base", "svg"} & {
        tag for tag, _ in page.elements}
    for _, attrs in page.elements:
        assert not any(key.lower().startswith("on") for key in attrs)
        assert not {"src", "srcset", "style"} & attrs.keys()
        if "href" in attrs:
            assert re.fullmatch(r"#[a-z0-9-]+", attrs["href"])
    assert "@import" not in replay.CSS and "url(" not in replay.CSS


def test_print_rules_preserve_long_public_content_and_notices():
    transcript = fixture_transcript("hint", count=1)
    transcript["turns"][0]["answer"] = "Nội dung dài & < >\n" * 2000
    page = Document(replay.render_html([transcript]))
    assert transcript["turns"][0]["answer"] in page.content
    assert replay.NOTICE in page.content
    assert "Mode: hint" in page.content and transcript["notice"] in page.content
    css = replay.CSS.lower()
    assert "@media print" in css and "break-inside: auto" in css
    assert not re.search(r"(?:max-|min-)?height\s*:|overflow(?:-y)?\s*:\s*(?:hidden|clip)|"
                         r"display\s*:\s*none|visibility\s*:\s*hidden|line-clamp", css)
    assert "white-space: pre-wrap" in css and "overflow-wrap: anywhere" in css
