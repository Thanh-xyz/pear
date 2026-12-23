# Hợp đồng đầu vào prompt LLM-judge (AP552, offline)

`eval.chain_eval.build_llm_judge_prompt` chỉ dựng văn bản, không gọi client
hoặc parser response:

- `question`, `response`: chuỗi không rỗng sau `strip()`; nội dung đầu vào
  vẫn được giữ nguyên trong prompt.
- `mode`: chuỗi thuộc miền `TUTOR_MODES` (`hint`, `full`), mặc định `full`.
  Kiểm kiểu trước membership; kiểu sai gây `ValueError` có tên trường.
- `gold_answer`: chỉ chuỗi hoặc `None`. `None` và `""` không tạo khối tham
  khảo; chuỗi khác rỗng giữ nguyên, kể cả `"0"`, tiếng Việt, ngoặc và LaTeX.
  Không ép object tùy ý thành văn bản hay gọi truthiness của object sai kiểu.
  Kiểu sai gây `ValueError` có tên `gold_answer`.

Bốn tiêu chí correctness, clarity, pedagogy, natural_vi và thang 1–5 không
thay đổi; hint vẫn không được lộ đáp án, full vẫn cần lời giải đầy đủ.

Kiểm offline:

```bash
.venv/bin/python -m pytest tests/test_tutor_judge_prompt_preflight.py tests/test_chain_eval.py
.venv/bin/python -m py_compile eval/chain_eval.py
```

Prompt hợp lệ **không** chứng minh điểm judge đúng, không thiên vị hay có
đồng thuận với con người. Đây chỉ là preflight builder, không chấm Tutor
thật, không sửa parser JSON, lịch replay hoặc cách tính agreement. Hợp
đồng parser AP052 và đối chứng tham khảo AP537 là phạm vi riêng.
