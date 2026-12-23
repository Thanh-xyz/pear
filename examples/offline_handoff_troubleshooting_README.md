# Chẩn đoán khi nhận bàn giao repo — chỉ offline (AP708 / AP6085)

Tài liệu **bổ trợ**, không thay README gốc, clean-clone rehearsal hoặc nghiệm
thu val/test. Chọn tình huống theo triệu chứng; chạy lệnh từ repo root với
môi trường `.venv` đã có. Không tự cài dependency, tải checkpoint hay bật server.
Các lệnh dưới đây là check đề xuất, **không phải log đã chạy/pass** của tài liệu.
Fixture/mock/synthetic chỉ kiểm hợp đồng code, không đo chất lượng model thật.

## 1. PhoBERT: công thức bị đổi hoặc batch khác chạy từng câu

- **Triệu chứng:** text sau segment mất ký hiệu toán, thứ tự batch đổi hoặc ba
  xác suất bị hiểu nhầm là một phân phối softmax.
- **Ví dụ hiện hữu:** [tiền xử lý offline](phobert_preprocessing_README.md),
  [fixture và callback giả](phobert_preprocessing_offline.py).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_phobert_preprocessing_example.py
  ```

- **Bằng chứng kỳ vọng:** spy chỉ nhận prose, công thức giữ nguyên; hash fixture
  và parity batch/single khớp; ba head correctness độc lập, không ép tổng bằng 1.
- **Không chứng minh:** tokenizer/truncation/padding, PyVi thật, checkpoint CPU,
  parity backend hoặc accuracy. Latency checkpoint chưa đo là `null`.

## 2. Chain: tổng cost bằng 0 dù response thiếu usage

- **Triệu chứng:** chi phí request thiếu usage hoặc retry trước đó bị mất được
  báo như miễn phí, hoặc tổng chỉ cộng lần thành công cuối.
- **Ví dụ hiện hữu:** [hợp đồng unknown usage/cost](chain_unknown_usage_cost_README.md).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_chain_unknown_usage_cost.py
  ```

- **Bằng chứng kỳ vọng:** `usage_missing` giữ token/cost là `None`;
  `prior_attempt_usage_unknown` giữ token hiện tại nhưng cost tổng unknown;
  trường hợp đối chứng có số đo 0 hợp lệ vẫn giữ 0.
- **Không chứng minh:** giá provider, usage thực, latency thực hoặc accuracy
  C0/C1/C2. Không sửa prompt, retry hay threshold để làm cost đẹp hơn.

## 3. Proxy: lỗi upstream thành completion hoặc lộ exception

- **Triệu chứng:** generation lỗi/text trống hoặc pipeline exception bị trình
  bày thành câu trả lời thành công, hoặc marker nhạy cảm xuất hiện ở response.
- **Ví dụ hiện hữu:** [ma trận fault injection](proxy_fault_matrix_README.md),
  [harness ASGI](proxy_fault_matrix_offline.py).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_proxy_fault_matrix_example.py
  ```

- **Bằng chứng kỳ vọng:** dependency failure trả 502 có envelope lỗi đã làm
  sạch, không completion thành công/marker; đối chứng synthetic trả 200.
  Request thiếu messages và model không hợp lệ lần lượt là 422 và 400.
- **Không chứng minh:** recovery của dependency production, availability, socket
  thật hoặc model trả lời đúng. `/stats` đếm bản ghi, không phải số thành công;
  exception trước log không được tự suy thành một bản ghi lỗi đã lưu.

## 4. Cache: upsert xong vẫn trả payload hoặc semantic neighbor cũ

- **Triệu chứng:** cùng khóa normalized nhưng answer/metadata cũ còn được chọn;
  embedding bị đổi/xóa nhưng semantic index không đồng bộ.
- **Ví dụ hiện hữu:** [normalized-question upsert](cache_upsert_README.md).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_cache_upsert.py
  ```

- **Bằng chứng kỳ vọng:** payload/index hiện hành thay cùng nhau; validation
  thất bại không publish trạng thái dở dang. Reader đã giữ snapshot cũ có thể
  hoàn tất với bản cũ, lookup mới sau publication dùng bản mới.
- **Không chứng minh:** tương đương toán học, hit-rate thực, latency hay
  single-flight inference. `len(cache)` là số khóa normalized đang hoạt động,
  không phải số lượt ghi; vector cố định là synthetic.

## 5. Báo cáo: bảng khớp nhau nhưng strict vẫn FAIL

- **Triệu chứng:** số draft/slide lệch artifact, hoặc đối soát số PASS nhưng
  phần held-out còn pending khiến strict FAIL.
- **Ví dụ hiện hữu:** [đối soát báo cáo](report_reconciliation_README.md),
  [walkthrough synthetic](report_reconciliation_offline.py).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_report_reconciliation_offline.py
  ```

- **Bằng chứng kỳ vọng:** fixture sạch khớp 8 ô mapped; thay một số tạo mismatch;
  strict vẫn FAIL khi còn 6 tag pending; held-out JSON giữ `null` và n unknown.
  Đây là kỳ vọng fixture, không phải metric hay số test pass của đợt bàn giao.
- **Không chứng minh:** tính đúng của quan sát nguồn, số prose không mapping,
  split/leakage, khoảng tin cậy hoặc nghiệm thu khoa học. Không điền số giả vào
  `[PENDING_TEST_RESULT]` để qua strict.

## 6. Import/README: nghi lệnh “offline” âm thầm mở mạng hoặc backend

- **Triệu chứng:** import khởi tạo DB/client/model, hoặc lệnh README mới chưa
  được phân loại và bằng chứng/fingerprint không còn khớp.
- **Bằng chứng hiện hữu:** [test import boundary](../tests/test_offline_import_boundary.py)
  và [test inventory](../tests/test_readme_command_inventory.py).
- **Check offline cho phép:**

  ```bash
  .venv/bin/python -m pytest -q tests/test_offline_import_boundary.py tests/test_readme_command_inventory.py
  git diff --check
  ```

- **Bằng chứng kỳ vọng:** subprocess import được guard trước import; các
  negative control bị chặn. Test inventory phát hiện block/fingerprint/entrypoint
  lỗi và từ chối coi lệnh live là offline trong fixture.
- **Không chứng minh:** đã thực thi mọi lệnh README hoặc inventory repo hiện
  tại hoàn toàn mới, lifespan/inference an toàn, hay clean-clone Run All pass.
  `git diff --check` chỉ kiểm lỗi whitespace của diff, không kiểm hành vi.

## Cách đọc kết quả và điểm dừng bắt buộc

- **Unknown/null không phải zero:** chưa đo/thiếu usage/giá chưa xác minh phải
  giữ unknown/null. Chỉ dùng 0 khi có bằng chứng số đo bằng 0; không quy token
  unknown thành miễn phí hoặc thay held-out pending bằng metric synthetic.
- **Request/response lỗi không phải model sai:** lỗi schema, timeout, payload
  thiếu hoặc upstream error là lỗi thực thi. Không tự gán nhãn routing 3,
  không tính là câu sai toán khi chưa có response hợp lệ và quy tắc đánh giá.
- **Synthetic không phải nghiệm thu val/test:** mock logits, vector cache,
  fake client và bảng số bịa chỉ là bằng chứng hợp đồng. Số dòng, findings,
  mẫu chọn và mẫu đã review là các đại lượng riêng; chưa đo ghi unknown.
- **Dừng xin coordinator duyệt class B** trước API/live inference, thu/sửa
  nhãn, gold/split hoặc đổi threshold. Không coi pytest pass là giấy phép chạy
  job thật. Không mở secret hoặc sao chép credential vào issue/log.
- **Không tự thao tác test-once (class C)**, không chạy `--confirm-test-once`;
  không dừng/restart/sửa file pin của driver đang chạy. Báo task ID, triệu chứng,
  test đã chạy, exit code và artifact không chứa secret để coordinator xử lý.
- Nếu thiếu dependency/file hoặc guard báo mạng: dừng, ghi BLOCKED/phạm vi
  chưa kiểm; không bỏ guard, nới assertion, tải model hay sửa/xóa dữ liệu.
  Không chạy lại notebook chỉ để tạo vẻ đã nghiệm thu; tài liệu này không yêu
  cầu thay notebook, output, dataset, README chung hay tracking của coordinator.
