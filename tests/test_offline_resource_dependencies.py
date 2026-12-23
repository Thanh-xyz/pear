import json
import socket

import pytest

from scripts.check_offline_resource_dependencies import check_dependencies, main


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('Network forbidden')
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)


def scan(tmp_path, text):
    (tmp_path / 'index.html').write_text(text, encoding='utf-8')
    return check_dependencies(tmp_path, ['index.html'])


def test_remote_resources_and_citations(tmp_path):
    result = scan(tmp_path, '''<a href="https://paper.test/paper">paper</a>
<img src="https://cdn.test/a" srcset="//cdn.test/b 1x, https://cdn.test/c 2x">
<script src="//cdn.test/js"></script><link rel="stylesheet" href="https://cdn.test/css">
<iframe src="https://cdn.test/frame"></iframe>
<style>@import "//cdn.test/import"; p {background:url(https://cdn.test/image)}</style>''')
    assert result['verdict'] == 'FAIL'
    remote = [x for x in result['findings'] if x['kind'] == 'remote_resource']
    assert len(remote) == 8
    assert all(x['file'] == 'index.html' and x['line'] >= 2 and x['column'] > 0 for x in remote)
    assert next(x for x in result['findings'] if x['kind'] == 'hyperlink')['severity'] == 'info'


def test_inline_local_missing(tmp_path):
    (tmp_path / 'a b.png').write_bytes(b'fixture')
    result = scan(tmp_path, '''<img src="a%20b.png?v=1#x"><img src="#symbol">
<img src="data:image/png;base64,YQ=="><img src="missing.png">''')
    assert [x['kind'] for x in result['findings']] == ['local_present', 'fragment', 'inline_data', 'missing_or_unsafe_local']


@pytest.mark.parametrize('target', ['../outside.txt', '%2e%2e/outside.txt', '/etc/passwd', 'file:///etc/passwd', '..%5coutside.txt'])
def test_outside_paths(tmp_path, target):
    assert scan(tmp_path, f'<img src="{target}">')['findings'][0]['kind'] == 'outside_root'


def test_no_follow_and_no_outside_read(tmp_path, monkeypatch):
    from scripts.check_offline_resource_dependencies import Checker
    root = tmp_path / 'bundle'
    root.mkdir()
    (tmp_path / 'outside.css').write_text('@import "https://never.test";')
    (root / 'link.css').symlink_to(tmp_path / 'outside.css')
    (root / 'dir').symlink_to(tmp_path, target_is_directory=True)
    (root / 'evil.html').symlink_to(tmp_path / 'outside.css')
    result = scan(root, '<link rel="stylesheet" href="link.css"><img src="dir/outside.css">')
    assert all(x['kind'] == 'missing_or_unsafe_local' for x in result['findings'])
    assert check_dependencies(root, ['evil.html', '../outside.css'])['verdict'] == 'FAIL'
    assert len(result['findings']) == 2


def test_recursive_css_and_cycle(tmp_path):
    (tmp_path / 'styles').mkdir()
    (tmp_path / 'styles' / 'a.css').write_text('@import url("b.css");')
    (tmp_path / 'styles' / 'b.css').write_text('@import "a.css";\np{background:url(//remote.test/p)}')
    result = scan(tmp_path, '<link rel="stylesheet" href="styles/a.css">')
    remote = next(x for x in result['findings'] if x['kind'] == 'remote_resource')
    assert remote['file'] == 'styles/b.css' and remote['line'] == 2
    assert len(result['findings']) == 4


@pytest.mark.parametrize('css', ['p{background:url(var(--x))}', r'p{background:u\72l(foo)}', 'p{background:image-set("x" 1x)}', '@import broken;', '/* unfinished'])
def test_css_limitations(tmp_path, css):
    result = scan(tmp_path, f'<style>{css}</style>')
    assert result['verdict'] == 'WARN'
    assert any(x['kind'] == 'unsupported_css' for x in result['findings'])
    assert result['limitations']


def test_style_attributes_comments_and_srcset_limits(tmp_path):
    result = scan(tmp_path, '''<style>/* url(https://ignored.test) */</style>
<p style="background: url('//real.test/a')"></p>
<img srcset="data:image/png;base64,YQ== 1x, //other.test/x 2x">''')
    assert sum(x['kind'] == 'remote_resource' for x in result['findings']) == 1
    assert any(x['kind'] == 'unsupported_srcset' for x in result['findings'])


def test_dynamic_content_warns(tmp_path):
    result = scan(tmp_path, '<base href="https://remote.test/"><script>fetch("x")</script><iframe srcdoc="x"></iframe>')
    assert result['verdict'] == 'WARN'


def test_explicit_inputs_cli_and_readonly(tmp_path, capsys):
    (tmp_path / 'index.html').write_text('<a href="https://paper.test">paper</a>')
    (tmp_path / 'not-listed.html').write_text('<img src="https://bad.test">')
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert main(['--bundle-root', str(tmp_path), '--html', 'index.html']) == 0
    assert json.loads(capsys.readouterr().out)['verdict'] == 'PASS'
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    with pytest.raises(ValueError):
        check_dependencies(tmp_path, [])
    assert main(['--bundle-root', str(tmp_path), '--html', 'missing.html']) == 1


def test_current_renderer_html_with_synthetic_inputs(tmp_path):
    from scripts.render_offline_slides import render_outline, CONTENT, VISUAL, NOTES
    from scripts.render_offline_report import render_report
    from scripts.render_offline_demo_replay import render_html
    outline = '\n'.join(f'### Slide {n} — Synthetic\n{CONTENT}\ntext\n{VISUAL}\ntext\n{NOTES}\ntext' for n in range(1, 17))
    slide_html = render_outline(outline)
    report_html = render_report('# Synthetic\n\nplain text', source_dir=tmp_path, asset_root=tmp_path)
    replay_html = render_html([])
    for name, html in [('slides.html', slide_html), ('report.html', report_html), ('replay.html', replay_html)]:
        (tmp_path / name).write_text(html, encoding='utf-8')
    result = check_dependencies(tmp_path, ['slides.html', 'report.html', 'replay.html'])
    assert result['verdict'] == 'PASS'


@pytest.mark.parametrize('quote', ['"', "'"])
def test_css_comment_delimiters_in_strings_do_not_hide_remote(tmp_path, quote):
    css = (f'p::before{{content:{quote}/*{quote}}}'
           'p{background:url(https://cdn.test/a)}'
           f'p::after{{content:{quote}*/{quote}}}')
    result = scan(tmp_path, f'<style>{css}</style>')
    assert result['verdict'] == 'FAIL'
    remote = [x for x in result['findings'] if x['kind'] == 'remote_resource']
    assert len(remote) == 1 and remote[0]['target'] == 'https://cdn.test/a'


@pytest.mark.parametrize('value', [
    'url(https://paper.test/example)',
    '@import url(https://paper.test/example)',
    '/* url(https://paper.test/example) */',
])
def test_css_ordinary_strings_are_not_resources(tmp_path, value):
    result = scan(tmp_path, f'<style>p::before{{content:"{value}"}}</style>')
    assert result['verdict'] == 'PASS'
    assert result['findings'] == []


def test_css_comments_and_quoted_resource_targets(tmp_path):
    result = scan(tmp_path, '''<style>
/* "unterminated string url(https://ignored.test) */
p::before{content:"/*"}
p{background:url("https://cdn.test/a/*literal*/image")}
@import /* real comment */ "//cdn.test/style.css";
</style>''')
    assert result['verdict'] == 'FAIL'
    remote = [x for x in result['findings'] if x['kind'] == 'remote_resource']
    assert [(x['target'], x['line']) for x in remote] == [
        ('https://cdn.test/a/*literal*/image', 4), ('//cdn.test/style.css', 5)]


@pytest.mark.parametrize('css', ['p{content:"unterminated}', 'p{content:"bad\nstring"}', '/* unclosed'])
def test_css_unterminated_lexical_construct_warns(tmp_path, css):
    result = scan(tmp_path, f'<style>{css}</style>')
    assert result['verdict'] == 'WARN'
    assert any(x['kind'] == 'unsupported_css' for x in result['findings'])


@pytest.mark.parametrize('html,attribute', [
    ('<img src="https://cdn.test/a" src="data:image/png;base64,YQ==">', 'src'),
    ('<img SRC="https://cdn.test/a" sRc="data:image/png;base64,YQ==">', 'src'),
    ('<link rel="stylesheet" href="https://cdn.test/a" href="data:text/css,">', 'href'),
    ('<img srcset="https://cdn.test/a 1x" srcset="data:image/png;base64,YQ== 1x">', 'srcset'),
])
def test_duplicate_attributes_keep_first_remote_and_warn(tmp_path, html, attribute):
    result = scan(tmp_path, html)
    assert result['verdict'] == 'FAIL'
    assert any(x['kind'] == 'remote_resource' and x['target'] == 'https://cdn.test/a'
               for x in result['findings'])
    duplicate = [x for x in result['findings'] if x['kind'] == 'duplicate_attribute']
    assert len(duplicate) == 1
    assert duplicate[0]['target'] == attribute and duplicate[0]['severity'] == 'warning'


def test_duplicate_hyperlink_is_not_resource(tmp_path):
    result = scan(tmp_path, '<a href="https://paper.test/first" href="https://paper.test/last">paper</a>')
    assert result['verdict'] == 'WARN'
    assert [x['target'] for x in result['findings'] if x['kind'] == 'hyperlink'] == ['https://paper.test/first']
    assert not any(x['kind'] == 'remote_resource' for x in result['findings'])
