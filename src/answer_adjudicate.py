"""Second-pass grading of answers the strict grader left unknown.

Offline and conservative: a verdict is given only when both sides reduce to a
number or a choice letter. Everything else stays None for manual review. This
module never changes the frozen grader or a collection ledger.
"""
from __future__ import annotations

import ast
import math
import operator
import re

VERSION = "adjudicate-v1"

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow}
_FUNCS = {"sqrt": math.sqrt, "comb": math.comb}
_GROUP = r"\{((?:[^{}]|\{[^{}]*\})*)\}"


def _walk(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id == "pi":
        return math.pi
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _walk(node.operand)
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _walk(node.left), _walk(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 64 or abs(left) > 1e6):
            raise ValueError("power too large")
        return _BINARY[type(node.op)](left, right)
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS and not node.keywords):
        args = [_walk(arg) for arg in node.args]
        if node.func.id == "comb" and max(args, default=0) > 1000:
            raise ValueError("binomial too large")
        return _FUNCS[node.func.id](*args)
    raise ValueError("unsupported syntax")


def evaluate(text: str) -> float | None:
    """Value of a closed numeric LaTeX expression, or None."""
    s = text.strip().strip("$").strip()
    if "_" in s:  # subscripts and bases; Python would read 1_0 as ten
        return None
    s = re.sub(r"\\[()\[\]]|\\left|\\right|\\[,;!]|\\\$|\$|\^\s*\{?\\circ\}?", "", s)
    s = s.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    # "3\frac12" or "3 1/2" is a mixed number, not a product.
    if re.search(r"\d\s*\\frac|\d\s+\d", s):
        return None
    previous = None
    while previous != s:
        previous = s
        s = re.sub(r"\\frac\s*(\d)\s*(\d)", r"((\1)/(\2))", s)
        s = re.sub(r"\\frac\s*" + _GROUP + r"\s*" + _GROUP, r"((\1)/(\2))", s)
        s = re.sub(r"\\binom\s*" + _GROUP + r"\s*" + _GROUP, r"comb(\1,\2)", s)
        s = re.sub(r"\\sqrt\s*" + _GROUP, r"sqrt(\1)", s)
    s = re.sub(r"\\cdot|\\times", "*", s).replace(r"\pi", "pi")
    s = s.replace("{", "(").replace("}", ")").replace("^", "**")
    s = re.sub(r"(?<![\d.])0+(?=\d)", "", s)
    s = re.sub(r"(?<=[\d)])\s*(?=\(|pi|sqrt|comb)", "*", s)
    s = re.sub(r"(?<=pi)\s*(?=[\d(])", "*", s)
    try:
        return float(_walk(ast.parse(s.strip(), mode="eval").body))
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError,
            RecursionError, MemoryError):
        return None


def _letter(text: str) -> str | None:
    s = re.sub(r"\\text\s*\{([^{}]*)\}", r"\1", text).strip(" .'\"$")
    match = (re.fullmatch(r"(?:.*\bghi:\s*)?\(?([A-D])\)?", s)
             or re.match(r"\(([A-D])\)\s", s))
    return match.group(1) if match else None


def _numbers(candidate: str) -> list[float]:
    """Readings of a candidate; more than one when the locale is ambiguous."""
    s = candidate.strip().strip("$").rstrip(".").strip()
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        return [float(s.replace(".", "")), float(s)] if s.count(".") == 1 else [float(s.replace(".", ""))]
    unit = re.fullmatch(r"(-?\d+)\s+[^\W\d_]+(?:\s[^\W\d_]+)?", s)
    # "5 triệu" or "3 nghìn" scale the number; they are not units.
    if unit and not re.search(r"nghìn|ngàn|triệu|tỷ|tỉ|trăm|chục|phần|rưỡi", s, re.I):
        return [float(unit.group(1))]
    value = evaluate(s)
    return [] if value is None else [value]


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)


def adjudicate(candidate: str | None, gold: str, answer_type: str) -> bool | None:
    """True/False when decidable from the extracted final answer, else None."""
    if not candidate or not candidate.strip():
        return None
    candidate = candidate.strip()
    if candidate.count("}") > candidate.count("{"):
        candidate = candidate.lstrip("} ")

    gold_letter = _letter(gold) if answer_type == "mcq" or r"\text" in gold else None
    if answer_type == "mcq" or gold_letter:
        got = _letter(candidate)
        return None if got is None or gold_letter is None else got == gold_letter

    plain_gold = gold.strip().strip("$")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+", plain_gold):
        plain_gold = plain_gold.replace(",", "")
    expected = evaluate(plain_gold)
    if expected is None or ";" in candidate or "," in candidate:
        return None
    *left, final = (part.strip() for part in candidate.split("="))
    # "h+k = 13" names the answer; "x^2 = 16" does not.
    for part in left:
        value = evaluate(part)
        if not (re.fullmatch(r"[a-zA-Z](\s*[+\-]\s*[a-zA-Z])*", part)
                or (value is not None and evaluate(final) is not None and _same(value, evaluate(final)))):
            return None
    if final.endswith(("%", r"\%")):
        # 35% may mean 35 or 0.35: accept the match, never call a mismatch wrong.
        values = _numbers(final.rstrip("\\% "))
        return True if any(_same(v, expected) for v in values) else None
    values = _numbers(final)
    return any(_same(v, expected) for v in values) if values else None
