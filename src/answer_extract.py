"""Trích đáp án từ output của LLM và so khớp với đáp án chuẩn.

3 loại đáp án:
  - mcq    : A/B/C/D           (ViMathQA, VNHSGE)
  - number : một con số         (ViGSM8K)
  - expr   : biểu thức LaTeX    (MATH)

Hàm chính: `grade(output_text, gold, answer_type) -> (pred, correct)`.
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
    r"(?:\s*cuối\s*cùng)?(?:\s*đúng)?(?:\s*là)?\s*\**\s*[:：]\s*(.+)",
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
    # bỏ $...$, \( \), \[ \]
    s = re.sub(r"^\$+|\$+$", "", s.strip())
    s = s.replace("\\(", "").replace("\\)", "").replace("\\[", "").replace("\\]", "")
    return s.strip().rstrip(".").strip()


def extract_final(text: str) -> str | None:
    """Đoạn chứa đáp án cuối cùng; None nếu không tìm thấy."""
    if not text:
        return None
    matches = _FINAL_RE.findall(text)
    if matches:
        seg = matches[-1]
        boxed = last_boxed(seg)
        return _clean(boxed if boxed is not None else seg)
    boxed = last_boxed(text)
    if boxed is not None:
        return _clean(boxed)
    return None


# ----------------------------------------------------------------------------
# 2. Trắc nghiệm
# ----------------------------------------------------------------------------
_LETTER_RE = re.compile(r"(?<![A-Za-zÀ-ỹ])([A-D])(?![A-Za-zÀ-ỹ])")
_CHOOSE_RE = re.compile(r"(?:chọn|đáp\s*án)\s*(?:đúng\s*)?(?:là\s*)?[:：]?\s*\**\(?([A-D])\b", re.IGNORECASE)


def extract_choice(text: str) -> str | None:
    final = extract_final(text)
    if final:
        m = _LETTER_RE.search(final)
        if m:
            return m.group(1)
    m = _CHOOSE_RE.findall(text or "")
    return m[-1].upper() if m else None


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
        if len(lhs) <= 2:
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
    t = re.sub(r"\\frac\{(-?\d+)\}\{(-?\d+)\}", r"(\1)/(\2)", s)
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
# 5. API chính
# ----------------------------------------------------------------------------
def grade(output_text: str, gold: str, answer_type: str) -> tuple[str | None, bool]:
    """Trả về (đáp án trích được, đúng/sai)."""
    if answer_type == "mcq":
        pred = extract_choice(output_text)
        return pred, pred is not None and pred == str(gold).strip().upper()
    if answer_type == "number":
        final = extract_final(output_text)
        val = parse_number(final)
        return (None if val is None else f"{val:g}"), numbers_equal(val, parse_number(str(gold)))
    if answer_type == "expr":
        final = extract_final(output_text)
        return final, exprs_equal(final, gold)
    raise ValueError(f"answer_type không hợp lệ: {answer_type}")
