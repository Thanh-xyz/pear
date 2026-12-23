import pytest

from src.answer_adjudicate import adjudicate


@pytest.mark.parametrize('candidate,gold,kind,verdict', [
    ('325.000', '325,000', 'number', True),
    ('4.000', '4000', 'number', True),
    ('400 con', '400', 'number', True),
    ('35%', '35', 'number', True),
    ('35%', '0.35', 'number', None),
    ('5 triệu', '5', 'number', None),
    (r'\binom{11}{2}', '55', 'expr', True),
    (r'\binom{5}{2}\left(\frac{2}{5}\right)^2\left(\frac{3}{5}\right)^3', r'\frac{216}{625}', 'expr', True),
    (r'\binom{6}{2} \cdot 3^3', '24', 'expr', False),
    ('} 17', '17', 'expr', True),
    ('8', r'\$ 5', 'expr', False),
    (r'\sin 225^\circ = -\frac{\sqrt{2}}{2}', r'-\frac{\sqrt{2}}{2}', 'expr', None),
    ('x^2 = 16', '16', 'expr', None),
    ('h+k=13', '8', 'expr', False),
    (r'\frac{3}{6}=\frac{1}{2}', r'\dfrac13', 'expr', False),
    ('005', '125', 'expr', False),
    ("' ghi: D", 'D', 'mcq', True),
    ('C', r'\text{(A)}', 'expr', False),
    ('(D) Đường thẳng', r'\text{(D)}', 'expr', True),
    ('x=1; x=11', '12', 'expr', None),
    ('x', '2', 'expr', None),
    (r'3\frac12', r'\frac32', 'expr', None),
    (r'1103_6', '553', 'expr', None),
    (r'9^{9^{9}}', '1', 'expr', None),
    ('__import__("os")', '1', 'expr', None),
    (None, '1', 'number', None),
])
def test_adjudicate(candidate, gold, kind, verdict):
    assert adjudicate(candidate, gold, kind) is verdict
