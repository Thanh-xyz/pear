"""Trích đáp án từ output của LLM và so khớp với đáp án chuẩn.

3 loại đáp án:
  - mcq    : A/B/C/D           (ViMathQA, VNHSGE)
  - number : một con số         (ViGSM8K)
  - expr   : biểu thức LaTeX    (MATH)

Hàm chính: `grade(output_text, gold, answer_type) -> (pred, correct)`.
Không chấm được trả (None, None), không phải model sai. `grade_detailed`
giữ candidate/reason để review. parse_number/numbers_equal là helper legacy.
"""
from __future__ import annotations

import ast
import re
from fractions import Fraction

# ----------------------------------------------------------------------------
# 1. Tìm "đoạn đáp án cuối cùng" trong output
# ----------------------------------------------------------------------------
_FINAL_RE = re.compile(
    r"(?:đáp\s*án|đáp\s*số|kết\s*quả|final\s*answer|answer)"
    r"(?:\s*cuối\s*cùng)?(?:\s*đúng)?(?:\s*là)?\s*\**\s*[:：][ \t]*",
    re.IGNORECASE,
)


def last_boxed(text: str) -> str | None:
    """Nội dung của \\boxed{...} cuối cùng (xử lý ngoặc lồng nhau)."""
    idx = max(text.rfind("\\boxed{"), text.rfind("\\fbox{"))
    if idx < 0:
        return None
    i = text.index("{", idx)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j]
    return None


def _clean(s: str) -> str:
    s = s.strip().strip("*").strip()
    s = s.replace("\u00a0", " ").replace("\u202f", " ")
    # Chỉ gỡ wrapper ngoài; không nối "1\\(3\\)" thành "13".
    for left, right in [("$$", "$$"), ("$", "$"), ("\\(", "\\)"), ("\\[", "\\]")]:
        if s.startswith(left) and s.endswith(right) and len(s) >= len(left) + len(right):
            s = s[len(left):-len(right)].strip()
    return s.strip().rstrip(".").strip()


def _final_candidate(text: str) -> tuple[str | None, str]:
    if not text:
        return None, "missing_final"
    matches = list(_FINAL_RE.finditer(text))
    if matches:
        seg = _clean(text[matches[-1].end():].split("\n", 1)[0])
        if not seg:
            return None, "missing_final"
        if re.search(r"\b(?:hoặc|or)\b", seg, re.IGNORECASE):
            return None, "ambiguous_final"
    else:
        idx = max(text.rfind("\\boxed{"), text.rfind("\\fbox{"))
        if idx < 0:
            return None, "missing_final"
        # Last boxed fallback is allowed only when it ends the response.
        seg = re.sub(r"(?:\\\)|\\\]|[$*.\s])+$", "", text[idx:])
    if seg.startswith(("\\boxed{", "\\fbox{")):
        boxed = last_boxed(seg)
        if boxed is None:
            return None, "malformed_final"
        # Extra boxes, operators or alternatives must not disappear.
        prefix = "\\boxed{" if seg.startswith("\\boxed{") else "\\fbox{"
        if seg != prefix + boxed + "}":
            return None, "ambiguous_final"
        return _clean(boxed), "extracted"
    return seg, "extracted"


def extract_final(text: str) -> str | None:
    """Last explicit marker wins, including an empty final; no stale-box reuse."""
    return _final_candidate(text)[0]


# ----------------------------------------------------------------------------
# 2. Trắc nghiệm
# ----------------------------------------------------------------------------
_LETTER_RE = re.compile(r"(?<![A-Za-zÀ-ỹ])([A-D])(?![A-Za-zÀ-ỹ])")
_CHOOSE_RE = re.compile(r"(?:chọn|đáp\s*án)\s*(?:đúng\s*)?(?:là\s*)?[:：]?\s*\**\(?([A-D])\b", re.IGNORECASE)


def extract_choice(text: str) -> str | None:
    def choice(candidate):
        value = _clean(candidate)
        wrapper = re.fullmatch(r"\\(?:text|mathrm|mathbf)\{([A-Da-d])\}", value)
        if wrapper:
            value = wrapper[1]
        m = re.match(r"^(?:\(([A-D])\)|([A-D]))(?=$|[\s.:：)])", value, re.IGNORECASE)
        if not m:
            return None
        rest = value[m.end():].strip()
        if rest and (not rest.startswith((".", ":", "：", ")"))
                     or _LETTER_RE.search(rest.upper()) or re.search(r"\b(?:hoặc|or)\b", rest, re.I)):
            return None
        return (m[1] or m[2]).upper()
    final = extract_final(text)
    if _FINAL_RE.search(text or "") or final is not None:
        return choice(final) if final is not None else None
    matches = list(_CHOOSE_RE.finditer(text or ""))
    if not matches:
        # A response consisting only of one choice is itself a final answer.
        # Keep the fallback narrow: a paragraph beginning with a letter is not
        # enough, and an empty/ambiguous explicit final above still takes priority.
        bare = _clean(text or "")
        if re.fullmatch(r"(?:\([A-D]\)|[A-D]|[A-D]\.\s*(?:đúng|sai|true|false))", bare, re.I):
            return choice(bare)
        return None
    last = matches[-1]
    if re.search(r"\bkhông\s*$", text[:last.start()], re.I):
        return None
    return choice(last[1] + text[last.end():].split("\n", 1)[0])


# ----------------------------------------------------------------------------
# 3. Số
# ----------------------------------------------------------------------------
_NUM_RE = re.compile(
    r"-?(?:\d{1,3}(?:[ ]\d{3})+|\d+)(?:[.,]\d+)*(?:\s*/\s*\d+)?"
)


def _latex_to_plain(s: str) -> str:
    s = re.sub(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    s = re.sub(r"\\text\{[^{}]*\}", " ", s)
    s = s.replace("\\%", "").replace("%", "").replace("\\,", "").replace("\\!", "")
    s = s.replace("{", "").replace("}", "")
    return s


def parse_number(s: str | None) -> float | None:
    """Đọc số theo cả quy ước Việt Nam (1.500 = 1500; 3,5 = 3.5) lẫn quốc tế (1,500 = 1500)."""
    if not s:
        return None
    s = _latex_to_plain(s.replace("\u00a0", " ").replace("\u202f", " "))
    m = _NUM_RE.search(s)
    if not m:
        return None
    tok = m.group(0).replace(" ", "")
    if "/" in tok:
        a, b = tok.split("/", 1)
        na, nb = parse_number(a), parse_number(b)
        if na is None or not nb:
            return None
        return na / nb
    neg = tok.startswith("-")
    t = tok.lstrip("-")
    if "." in t and "," in t:
        dec = "." if t.rfind(".") > t.rfind(",") else ","
        t = t.replace("," if dec == "." else ".", "").replace(dec, ".")
    else:
        for sep in (".", ","):
            if sep in t:
                groups = t.split(sep)
                is_thousands = (
                    len(groups) > 2 or len(groups[1]) == 3
                ) and all(len(g) == 3 for g in groups[1:]) and groups[0] != "0" and 1 <= len(groups[0]) <= 3
                t = t.replace(sep, "") if is_thousands else (t.replace(sep, ".") if len(groups) == 2 else t)
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def numbers_equal(a: float | None, b: float | None, rel: float = 1e-6) -> bool:
    if a is None or b is None:
        return False
    return abs(a - b) <= rel * max(1.0, abs(b))


# ----------------------------------------------------------------------------
# 4. Biểu thức LaTeX (MATH)
# ----------------------------------------------------------------------------
def normalize_expr(s: str | None) -> str:
    if not s:
        return ""
    s = _clean(s)
    for a, b in [("\\dfrac", "\\frac"), ("\\tfrac", "\\frac"), ("\\left", ""), ("\\right", ""),
                 ("\\displaystyle", ""), ("\\!", ""), ("\\,", ""), ("\\;", ""), ("\\ ", ""),
                 ("^\\circ", ""), ("^{\\circ}", ""), ("\\%", ""), ("%", ""), ("\\$", ""),
                 ("\\text{", "{"), ("\\mbox{", "{"), ("\\textbf{", "{")]:
        s = s.replace(a, b)
    s = re.sub(r"\s+", "", s)
    # "x=5" -> "5" (chỉ khi vế trái là một biến ngắn)
    if s.count("=") == 1:
        lhs, rhs = s.split("=")
        if re.fullmatch(r"[A-Za-z](?:_\{?\d\}?|\d)?", lhs):
            s = rhs
    s = re.sub(r"\\frac(\d)(\d)", r"\\frac{\1}{\2}", s)   # \frac12 -> \frac{1}{2}
    s = re.sub(r"\\sqrt(\d)", r"\\sqrt{\1}", s)
    # Chỉ bỏ ngoặc của một chỉ số đơn hoặc nhóm bao trọn biểu thức.
    s = re.sub(r"([_^])\{([A-Za-z0-9])\}", r"\1\2", s)
    while s.startswith("{") and s.endswith("}"):
        depth = 0
        for i, char in enumerate(s):
            depth += (char == "{") - (char == "}")
            if depth == 0:
                break
        if depth or i != len(s) - 1:
            break
        s = s[1:-1]
    s = s.rstrip(".")
    if s.startswith("0."):
        pass
    elif re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def _expr_value(s: str) -> Fraction | None:
    """Tính số/phân số với +, -, *, / chính xác, không qua float hay eval."""
    if len(s) > 4096:
        return None
    t = re.sub(r"\\frac\{(-?\d+)\}\{(-?\d+)\}", r"((\1)/(\2))", s)
    if not re.fullmatch(r"[-+*/().\d]+", t or "x"):
        return None

    def evaluate(node: ast.AST) -> Fraction:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            # Đọc literal gốc: node.value có thể đã mất chính xác do chuyển sang float.
            return Fraction(ast.get_source_segment(t, node))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.UAdd):
                return evaluate(node.operand)
            if isinstance(node.op, ast.USub):
                return -evaluate(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
        raise ValueError("Biểu thức nằm ngoài các phép toán hữu tỉ được hỗ trợ")

    try:
        return evaluate(ast.parse(t, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError):
        return None


def exprs_equal(pred: str | None, gold: str | None) -> bool:
    a, b = normalize_expr(pred), normalize_expr(gold)
    if not a or not b:
        return False
    if a == b:
        return True
    va, vb = _expr_value(a), _expr_value(b)
    if va is not None and vb is not None:
        return va == vb
    try:  # nếu đã cài `math-verify` (pip install math-verify) thì dùng để so khớp chặt chẽ hơn
        from math_verify import parse, verify
        return bool(verify(parse(f"${gold}$"), parse(f"${pred}$")))
    except Exception:  # noqa: BLE001
        return False


# ----------------------------------------------------------------------------
# 5. Strict model-output grading; legacy source parser above stays unchanged.
# ----------------------------------------------------------------------------
GRADER_VERSION = "strict-output-v3"


def _strict_number(value: str) -> tuple[Fraction | None, str]:
    """One finite numeric literal/fraction; no prefix search or guessed locale."""
    value = _clean(value).replace("−", "-").replace("\\,", " ").replace("\\!", "")
    if not value or len(value) > 1024:
        return None, "unsupported_number_format"
    frac = re.fullmatch(r"\\[dt]?frac\{([^{}]+)\}\{([^{}]+)\}", value)
    parts = [frac[1], frac[2]] if frac else value.split("/")
    if len(parts) not in (1, 2):
        return None, "unsupported_number_format"

    def atom(raw):
        match = re.fullmatch(r"([+-]?)([^eE]+?)(?:[eE]([+-]?\d+))?", raw.strip())
        if not match:
            return None, "unsupported_number_format"
        sign, token, exp = match.groups()
        if exp and (len(exp.lstrip("+-")) > 3 or abs(int(exp)) > 300):
            return None, "unsupported_number_format"
        if " " in token:
            if not re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d+)?", token):
                return None, "unsupported_number_format"
            token = token.replace(" ", "").replace(",", ".")
        elif "." in token and "," in token:
            if re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d+", token):
                token = token.replace(",", "")
            elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", token):
                token = token.replace(".", "").replace(",", ".")
            else:
                return None, "unsupported_number_format"
        else:
            sep = "." if "." in token else ","
            groups = token.split(sep)
            if len(groups) > 2:
                if not re.fullmatch(r"[1-9]\d{0,2}(?:[.,]\d{3})+", token):
                    return None, "unsupported_number_format"
                token = token.replace(sep, "")
            elif len(groups) == 2:
                if (exp is None and len(groups[1]) == 3 and groups[0] != "0"
                        and re.fullmatch(r"[1-9]\d{0,2}", groups[0])):
                    return None, "ambiguous_numeric_locale"
                token = token.replace(",", ".")
        if not re.fullmatch(r"(?:\d+(?:\.\d+)?|\.\d+)", token):
            return None, "unsupported_number_format"
        try:
            return Fraction(sign + token + ("e"+exp if exp else "")), "exact_numeric"
        except (ValueError, ZeroDivisionError, OverflowError):
            return None, "unsupported_number_format"
    values = []
    for part in parts:
        number, reason = atom(part)
        if number is None:
            return None, reason
        values.append(number)
    if len(values) == 2 and values[1] == 0:
        return None, "unsupported_number_format"
    return (values[0] if len(values) == 1 else values[0] / values[1]), "exact_numeric"


def _rational_tuple(value: str) -> tuple[Fraction, ...] | None:
    """A parenthesized ordered tuple of exact rational expressions only.

    Commas separate coordinates here; unparenthesized lists, sets, intervals,
    symbolic coordinates and equations require review rather than guesses.
    """
    value = normalize_expr(value)
    if len(value) > 4096 or not value.startswith("(") or not value.endswith(")"):
        return None
    components = value[1:-1].split(",")
    if not 2 <= len(components) <= 16:
        return None
    values = tuple(_expr_value(part) for part in components)
    return values if all(item is not None for item in values) else None


def grade_detailed(output_text: str, gold: str, answer_type: str) -> dict:
    """Nullable verified verdict with a retained candidate and explicit reason.

    Symbolic rearrangement, ambiguous locale/units and malformed answers require
    review. No optional unpinned symbolic backend is silently used here.
    """
    if answer_type not in {"mcq", "number", "expr"}:
        raise ValueError(f"answer_type không hợp lệ: {answer_type}")
    candidate, reason = _final_candidate(output_text)
    result = dict(pred=None, correct=None, candidate=candidate, status=reason,
                  method=None, grader_version=GRADER_VERSION)
    def verified(pred, correct, method):
        result.update(pred=pred, correct=correct, status="correct" if correct else "incorrect", method=method)
        return result
    if answer_type == "mcq":
        if not re.fullmatch(r"[A-D]", str(gold).strip().upper()):
            result["status"] = "invalid_mcq_gold"
            return result
        pred = extract_choice(output_text)
        if pred is None:
            if candidate is not None:
                result["status"] = "ambiguous_or_invalid_choice"
            return result
        return verified(pred, pred == str(gold).strip().upper(), "single_mcq_letter")
    if candidate is None:
        return result
    if answer_type == "number":
        value, why = _strict_number(candidate)
        if value is None:
            result["status"] = why
            return result
        target, why = _strict_number(str(gold))
        if target is None:
            result["status"] = "ambiguous_numeric_locale" if why == "ambiguous_numeric_locale" else "invalid_numeric_gold"
            return result
        return verified(str(value), value == target, "exact_numeric")
    for unit in ("%", "\\circ", "\\$"):
        if (unit in candidate) != (unit in str(gold)):
            result["status"] = "unit_context_required"
            return result
    a, b = normalize_expr(candidate), normalize_expr(gold)
    tuple_a, tuple_b = _rational_tuple(candidate), _rational_tuple(str(gold))
    if tuple_a is not None and tuple_b is not None:
        return verified(candidate, tuple_a == tuple_b, "exact_rational_tuple")
    va, vb = _expr_value(a), _expr_value(b)
    if va is not None and vb is not None:
        return verified(candidate, va == vb, "exact_rational_expression")
    numeric_syntax = re.sub(r"\\frac\{(-?\d+)\}\{(-?\d+)\}", r"((\1)/(\2))", a)
    brace_depth = 0
    balanced = True
    for char in a:
        brace_depth += (char == "{") - (char == "}")
        if brace_depth < 0:
            balanced = False
    balanced = balanced and brace_depth == 0
    if (a and a == b and len(a) <= 4096 and balanced
            and not re.fullmatch(r"[-+*/().\d]+", numeric_syntax)):
        return verified(candidate, True, "normalized_literal_expression")
    result["status"] = "unsupported_expression"
    return result


def grade(output_text: str, gold: str, answer_type: str) -> tuple[str | None, bool | None]:
    """Return (prediction, nullable correctness); unknown must not count as wrong."""
    result = grade_detailed(output_text, gold, answer_type)
    return result["pred"], result["correct"]
