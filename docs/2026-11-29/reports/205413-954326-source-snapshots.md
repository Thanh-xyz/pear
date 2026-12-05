# Báo cáo: snapshot bốn nguồn bằng các agent

- Ngày: **29/11/2026**, Asia/Ho_Chi_Minh; UTC ghi report: `2026-11-29T14:24:07.906372+00:00`.
- Run-id: `205413-954326-source-snapshots`, tạo bằng `src.reporting.new_report_run`; giữ lịch sử các report trước.
- Phạm vi: bốn nguồn public trong config, raw files đã pin SHA, manifest và giao diện đọc offline. **PASS cho snapshot/integrity/provenance contract**, **WARN cho license chưa xác minh và legacy loader chưa tích hợp**. Chưa chốt dataset sạch/benchmark.
- Kế hoạch: [source-snapshots.md](../../templates/history/source-snapshots.md), [data-pipeline.md](../../templates/plans/data-pipeline.md). Bàn giao trước: [bộ agent](204336-147846-agent-team-handoff.md).
- Nhánh: `docs/data-pipeline-plan`, code/config chưa commit. Bảo toàn thay đổi local có sẵn.

## Đã làm và phân công

1. `source_curator` sở hữu module `src/data_sources.py`, CLI `scripts/fetch_data.py`, test và `data/raw/**`; đã tải thật file gốc theo commit SHA, giữ raw bytes/card/metadata, không chạy dataset script hoặc decode ảnh.
2. `research_reader` kiểm độc lập bốn repo, revision/card/license/upstream, ghi [source-provenance.md](../../templates/notes/source-provenance.md) và discovery JSON có URL/hash/bằng chứng. Pin khớp curator ở cả bốn nguồn.
3. `qa_reviewer` chỉ đọc, review code và chạy reproducer tạm, kiểm độc lập byte/hash/count thực của toàn bộ snapshot. Writer sửa findings và thêm hồi quy; reviewer read-back PASS cho phạm vi đã kiểm.
4. `notebook_analyst` sở hữu notebook snapshot mới và artifact riêng; dùng chung logic reader/verify/inventory pandas, không viết lại quy tắc hoặc tải thêm dữ liệu.
5. Coordinator giữ pin config, full suite, verify/reuse, truy vết ID cũ, report/index/progress; tối đa ba subagent ngoài parent, không spawn thêm tầng con hoặc Git ghi.

Snapshot cuối xuất một lần từ staging, có lock writer hữu hạn và từ chối ghi đè snapshot tồn tại bị hỏng/sai scope. Raw files được đối chiếu size và LFS SHA-256 hoặc Git blob hash theo metadata tại SHA. CLI public không nạp `.env`, không dùng token/auth, không gọi model API của project.

## Kết quả tải thực tế

| Nguồn | Dòng raw | Partition | License card | Artifact local |
|---|---:|---:|---|---|
| math_vi | 7,500 | 7 | mit | [manifest](../../../data/raw/math_vi/21a5633873b6a120296cce3e2df9d5550074f4a3/manifest.json) |
| vigsm8k | 8,792 | 2 | mit | [manifest](../../../data/raw/vigsm8k/ea73073230d47321ee7f3b7e54934b827e13237a/manifest.json) |
| vimathqa | 8,211 | 2 | unknown | [manifest](../../../data/raw/vimathqa/80501cdf0bc65e95d4a0ded16110e817c542b6ed/manifest.json) |
| vnhsge | 250 | 1 | unknown | [manifest](../../../data/raw/vnhsge/b26ecb66cc1210ece56668aaa6dcf175aa4dd6b2/manifest.json) |
| **Tổng** | **24.753** | **12** | — | — |

- ViMathQA: `vimathqa_train_v1` **7.107**, `vimathqa_test_v1` **1.104**, config default.
- ViGSM8K: JSON gốc train **7.473**, test **1.319**. Dùng native index và row ordinal, không ép gold thành số.
- VNHSGE: Mathematics/test **250**, giữ cả raw image payload; chưa lọc về tập text-only 196 câu như dataset hiện có.
- MATH: chỉ train, bảy subject: algebra **1.744**, counting_and_probability **771**, geometry **870**, intermediate_algebra **1.295**, number_theory **869**, prealgebra **1.205**, precalculus **746**. Giữ cả level/hình trước lọc, đây là **tiếng Anh gốc**, chưa tạo bản dịch `math_vi`.

12 raw payload files: **32.025.157 byte**. Tất cả file upstream được chọn gồm README/.gitattributes: **32.045.792 byte**; thêm 4 metadata JSON tạo local thành 24 file được liệt kê, cộng 4 manifests là **28 file** trên đĩa. Không tải repo/config/split ngoài scope; dưới trần 500.000.000 byte. Đã sửa/loại/quarantine **0 dòng** trong đợt raw; trạng thái review nội dung là `not_reviewed`, không có nhãn routing mới.

## Revision, manifest và provenance

| Nguồn | Commit SHA |
|---|---|
| vimathqa | `80501cdf0bc65e95d4a0ded16110e817c542b6ed` |
| vigsm8k | `ea73073230d47321ee7f3b7e54934b827e13237a` |
| vnhsge | `b26ecb66cc1210ece56668aaa6dcf175aa4dd6b2` |
| math_vi | `21a5633873b6a120296cce3e2df9d5550074f4a3` |

Manifest mỗi nguồn ghi repo/config/original split, retrieval UTC, phiên bản thư viện, schema pandas, số dòng đo, file path/size/SHA-256/URL và upstream hash, license/evidence, locator theo config/split/row index. Reader giữ nguyên trường nguồn, thêm `_source`, `_source_revision`, `_source_config`, `_original_split`, `_raw_row_index`, `_raw_id` dạng chuỗi; native ID/index không bị thay.

ViMathQA/VNHSGE chưa khai license ở card đã pin, ghi `unknown`. ViGSM8K/MATH khai MIT; researcher kiểm thêm văn bản MIT upstream GSM8K/MATH ở commit riêng. Đó là bằng chứng khai báo và văn bản nguồn, chưa phải xác minh pháp lý cho mọi bản dẫn xuất hoặc kiểm từng dòng. Link nguồn primary cụ thể nằm trong [notes](../../templates/notes/source-provenance.md) và discovery JSON.

Môi trường đo: datasets **5.2.0**, huggingface-hub **2.4.0**, pandas **2.3.3**, pyarrow **25.0.1**; phiên bản requests và retrieval UTC riêng được giữ trong từng manifest. Chưa nâng thư viện trong đợt này.

## Kiểm chứng

- `.venv/bin/python -m pytest -q -p no:cacheprovider`: **176 passed in 1.09s**, gồm **29 test snapshot mới**. Test offline dùng fixture cho pinned requests/raw fidelity, row locator, byte cap, atomic failure/lock, sai scope/config, corruption/reuse, malformed manifest, totals/license tamper và CLI partial trace.
- `.venv/bin/python -m scripts.fetch_data --verify-only --json`: exit **0**, PASS cả bốn nguồn, hoàn toàn offline/read-only.
- `.venv/bin/python -m scripts.fetch_data --max-bytes 500000000 --json` chạy lại: exit **0**, bốn nguồn `reused=true`, chỉ đọc metadata pinned; không tải lại raw files. Toàn bộ 28 file giữ nguyên hash trước/sau verify và reuse.
- Reviewer độc lập đối chiếu SHA-256/size **24 retained files**, đếm trực tiếp Parquet/JSON **12 partition / 24.753 dòng** và kiểm DataFrame locators. Parent cũng đếm trực tiếp bằng PyArrow footer/JSON, kết quả khớp.
- Reviewer tái hiện và chốt các lỗi đã sửa: manifest sai hình dạng phải FAIL thay vì traceback; total rows/download bytes/license bị sửa phải FAIL; CLI giữ các nguồn đã hoàn tất và nguồn lỗi khi partial failure. Review không chứng nhận chất lượng toán/bản dịch.
- `git diff --check`, link/path, pattern credential trong file thay đổi và hash read-only được kiểm khi chốt. Không chạy lại suite chỉ vì đổi prose.

Hash code được QA chốt: `src/data_sources.py` = `bfe194ecc6908af8595d133101ad7a309b08acc5053c221580287761b2dd27a1`; `scripts/fetch_data.py` = `4c9e3e1c79ed2aea2f9f2dcd4f433490207b59027a99883c27ee00f33279cadb`.

## Truy vết dataset cũ và giới hạn

Dataset hiện có giữ nguyên **2.096 câu**: ViMathQA 900, ViGSM8K 1.000, VNHSGE 196; SHA-256 trước/sau `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`.

Đối chiếu chỉ đọc theo ID cũ: **2.096/2.096** có đúng một row locator trong raw tại pin mới; **0** gold khác nhau sau cách chuẩn hóa cũ. Sidecar lưu source/revision/config/original split/native ID/row index/file hashes. Việc khớp hiện tại không chứng minh commit từng được dùng ở lần tải lịch sử, không xác minh toán và không tự tạo correction. Question có thể chứa định dạng thêm từ legacy loader; chưa kiểm đồng nhất semantic toàn bộ.

Các lỗi QA từ đợt trước (11 nhóm trùng, 5 nhóm xuyên split, gold mâu thuẫn) chưa được xử lý hoặc đo lại. Raw snapshot thành công không làm dataset hiện tại đạt điều kiện benchmark. API model, translation/labeling và pilot không chạy; chi phí chưa đo là unknown, không ghi 0.

**Legacy `scripts/build_dataset.py` và `scripts/translate_math.py` chưa đọc snapshot/pin mới.** Config revision hiện phục vụ fetch/verify; không nói build/translate đã tái tạo theo pin. Giữ legacy script để tích hợp có kiểm tra ở đợt adapter/correction tiếp theo.

## Notebook và kiểm hình

[00_source_snapshots.ipynb](../../../notebooks/00_source_snapshots.ipynb) có **19 cell / 9 code / 1 figure**, lưu đầy đủ output đã kiểm. Run All cuối từ kernel `.venv/bin/python` sạch mất **2,947 giây**, execution counts 1–9, 0 cell lỗi. Bảng nguồn/config/split/revision/manifest hash/license, filter và 8 mẫu/4 bảng dùng chung module pandas; mẫu mặc định `not_reviewed`, không hiện bytes ảnh.

CLI verify-only và notebook khớp 24.753 dòng/12 partition cùng revision/hash. Cả 28 raw/manifest file, ba file code/config và processed dataset giữ nguyên hash trước/sau. Biểu đồ được agent và coordinator xem trực tiếp: trục bắt đầu 0, nhãn/số đọc rõ, không clipping. Các run cũ được giữ lịch sử, kết quả cuối nằm tại [execution.json](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/notebook/212349-438741-snapshot-notebook/execution.json), [verification.json](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/notebook/212349-438741-snapshot-notebook/verification.json), [PNG](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/notebook/212349-438741-snapshot-notebook/raw_rows_by_source.png).

Notebook SHA-256 cuối: `10b4a06d8a97678e89b235abd41999d0c6dba0c8836e8f29b225cd8f18fbe34b`. Bằng chứng chạy/kiểm hình không chứng nhận mẫu đã QA nội dung.

## Artifact, cách dùng và bàn giao

- [Notebook offline nguồn](../../../notebooks/00_source_snapshots.ipynb).
- [Evidence tổng hợp](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/evidence.json), [discovery nguồn](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/source-discovery.json), [live fetch](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/curator-result.json).
- [Offline verify](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/offline-verify.json), [reuse](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/reuse.json), [count độc lập](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/independent-counts.json), [hash raw](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/raw-hashes.json).
- [Locator dataset cũ](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/legacy-row-locators.jsonl), [summary](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/legacy-mapping-summary.json).

Artifact và data/raw bị Git ignore; chỉ có trên máy, cần giữ hoặc tải lại từ pin bằng CLI. File code/config/notebook/notes và tài liệu điều hướng còn local chưa commit. Bước tiếp theo là adapter chuẩn hóa đọc raw pinned, correction theo ID/hash/bằng chứng, sau đó dedup/grouped split; chưa tự bắt đầu các bước đó trong nhiệm vụ snapshot.

Git: không stage/commit/push/merge hoặc reset/revert/clean; bảo toàn các file tracked/untracked từ trước. Parent cập nhật README/ngày/progress/next-steps cùng report này.
