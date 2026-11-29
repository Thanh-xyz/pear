"""Prompt giải bài (dùng chung cho mọi tầng khi tạo nhãn).

Yêu cầu bắt buộc: dòng cuối có dạng "Đáp án: ..." để trích đáp án tự động.
Giữ prompt GIỐNG NHAU giữa các tầng để so sánh công bằng.
"""

SYSTEM_SOLVER = (
    "Bạn là giáo viên Toán giỏi. Hãy giải bài toán một cách ngắn gọn, lập luận từng bước rõ ràng. "
    "Dòng cuối cùng của câu trả lời BẮT BUỘC có dạng:\n"
    "Đáp án: <kết quả>"
)

ANSWER_FORMAT = {
    "mcq": "Ở dòng 'Đáp án:' chỉ ghi MỘT chữ cái A, B, C hoặc D.",
    "number": "Ở dòng 'Đáp án:' chỉ ghi MỘT con số (không kèm đơn vị, không giải thích).",
    "expr": "Ở dòng 'Đáp án:' chỉ ghi kết quả cuối cùng dưới dạng LaTeX ngắn gọn, không dùng dấu $.",
}


def solver_prompt(question: str, answer_type: str) -> str:
    return f"{question.strip()}\n\n{ANSWER_FORMAT[answer_type]}"


TRANSLATE_SYSTEM = (
    "Bạn là biên dịch viên chuyên ngành Toán. Dịch đề bài sau từ tiếng Anh sang tiếng Việt tự nhiên, "
    "dùng thuật ngữ Toán phổ thông Việt Nam. GIỮ NGUYÊN mọi công thức LaTeX, ký hiệu, con số và tên biến. "
    "Chỉ trả về bản dịch, không thêm lời giải hay ghi chú."
)
