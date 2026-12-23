"""AP702 synthetic presentation only; audit rules live in the production checker."""

from html import escape

import pandas as pd

from scripts.check_offline_slide_accessibility import check_html


CONTROL = '''<!doctype html>
<html lang="vi">
<head><meta charset="utf-8"><title>Rehearsal fixture</title>
<style>@media print { .slide { break-before: page; } }</style>
</head>
<body>
<nav><a href="#s1">Bắt đầu</a></nav>
<section class="slide" id="s1">
<h1>Cấu trúc offline</h1>
<p id="note">Mẫu tổng hợp, không phải slide thật.</p>
<a href="#s2" aria-label="Sau"></a>
</section>
<section class="slide" id="s2">
<h2>Kết thúc</h2>
<p id="end">Đọc và kiểm thủ công riêng.</p>
</section>
</body></html>'''

# Hand-authored oracle: code, enclosing slide (None = document), 1-based line.
# Never derived from checker output or the repo's renderer/test fixtures.
ORACLE = {
    'control': ('PASS', []),
    'duplicate_id': ('WARN', [('duplicate_id', 's2', 15)]),
    'missing_fragment': ('WARN', [('broken_fragment', 's1', 11)]),
    'unnamed_navigation': ('WARN', [('unnamed_navigation', 's1', 11)]),
    'missing_print_rule': ('WARN', [('missing_print_fallback', None, 1)]),
    'hidden_content': ('WARN', [('nojs_hidden_content', 's2', 15)]),
}


def fixtures():
    """Each mutation starts from CONTROL, never from the previous mutation."""
    replacements = {
        'duplicate_id': ('id="end"', 'id="note"'),
        'missing_fragment': ('href="#s2"', 'href="#absent"'),
        'unnamed_navigation': (' aria-label="Sau"', ''),
        'missing_print_rule': ('break-before: page;', 'color: black;'),
        'hidden_content': ('<p id="end">', '<p id="end" hidden>'),
    }
    cases = {'control': CONTROL}
    for name, (old, new) in replacements.items():
        assert CONTROL.count(old) == 1, name
        cases[name] = CONTROL.replace(old, new, 1)
    return cases


def escaped_source(html):
    """Display text only: no iframe, browser, script execution or resource load."""
    return '<pre>' + escape(html, quote=True) + '</pre>'


def collect():
    return {name: check_html(html) for name, html in fixtures().items()}


def tables(payloads):
    summaries, findings, manual = [], [], []
    assert set(payloads) == set(ORACLE)
    for case, payload in payloads.items():
        verdict, expected = ORACLE[case]
        actual = [(f['code'], f['slide_id'], f['line']) for f in payload['findings']]
        match = (payload['verdict'] == verdict and payload['slide_count'] == 2
                 and sorted(actual, key=repr) == sorted(expected, key=repr))
        summaries.append({
            'case': case, 'verdict': payload['verdict'], 'expected_verdict': verdict,
            'slide_count': payload['slide_count'], 'expected_slide_count': 2,
            'finding_count': len(actual), 'expected_finding_count': len(expected),
            'oracle_match': match,
        })
        # Outer reconciliation retains both unexpected and missing findings.
        for item in sorted(set(actual) | set(expected), key=repr):
            findings.append({
                'case': case, 'code': item[0], 'slide_id': item[1], 'line': item[2],
                'actual_count': actual.count(item), 'expected_count': expected.count(item),
                'oracle_match': actual.count(item) == expected.count(item),
            })
        for check in payload['manual_checks']:
            manual.append({'case': case, 'manual_check': check, 'review_status': 'not_reviewed'})
    return pd.DataFrame(summaries), pd.DataFrame(findings), pd.DataFrame(manual)
