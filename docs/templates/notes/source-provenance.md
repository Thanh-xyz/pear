# Nguồn và provenance: snapshot ngày 29/11/2026

- Task: `source-provenance-20261129`, vai trò `research_reader`.
- Run-id: `205413-954326-source-snapshots`; chỉ kiểm metadata/card công khai và hai văn bản license upstream, không tải payload dataset hoặc gọi model.
- Kết luận: **PASS** cho xác nhận revision/phạm vi/card; **WARN** cho quyền sử dụng chưa xác minh và hai nguồn không khai license. Số dòng dưới đây do card khai, chưa phải số đo đọc file của researcher.

| Nguồn | Revision SHA | Phạm vi snapshot | Dòng theo card | License card |
|---|---|---|---:|---|
| ViMathQA | `80501cdf0bc65e95d4a0ded16110e817c542b6ed` | default: vimathqa_train_v1 / vimathqa_test_v1 | 7.107 / 1.104 | unknown |
| ViGSM8K | `ea73073230d47321ee7f3b7e54934b827e13237a` | vi_train.json / vi_test.json; tương ứng train / test | không khai | mit |
| VNHSGE | `b26ecb66cc1210ece56668aaa6dcf175aa4dd6b2` | Mathematics / test | 250 | unknown |
| MATH (upstream của math_vi) | `21a5633873b6a120296cce3e2df9d5550074f4a3` | 7 chủ đề, chỉ train | 7.500 | mit |

## Bằng chứng theo nguồn

**ViMathQA:** [card tại revision](https://huggingface.co/datasets/vinhnq29/vietnamese-elementary-math/blob/80501cdf0bc65e95d4a0ded16110e817c542b6ed/README.md) chỉ có YAML metadata. Các trường được khai là question/answer/right_choice/instruction dạng string và choices dạng sequence[string]. Hai file được chọn là `data/vimathqa_train_v1-00000-of-00001.parquet` và `data/vimathqa_test_v1-00000-of-00001.parquet`. Không chọn các file ViGSM8K hay phiên bản ViMathQA khác cùng repo. Không có native ID, license hoặc mô tả upstream trong card đã kiểm; dùng locator file-hash/config/split/ordinal ở bước adapter, không suy license từ nguồn khác.

**ViGSM8K:** [card tại revision](https://huggingface.co/datasets/hllj/vi_gsm8k/blob/ea73073230d47321ee7f3b7e54934b827e13237a/README.md) khai MIT, mô tả bản dịch GSM8K bằng GPT-3.5; question/explanation/answer tách riêng, một số tên và đơn vị được giữ. Card mô tả index là thứ tự số, ví dụ answer là chuỗi; đây chưa phải schema quan sát từ raw JSON. Card không khai data_files/config/split counts: `default` và ánh xạ hai file JSON là contract loader cần curator kiểm. Card trỏ nguồn GSM8K/OpenAI; [LICENSE upstream tại commit](https://github.com/openai/grade-school-math/blob/3101c7d5072418e28b9008a6636bde82a006892c/LICENSE) có văn bản MIT. Chưa đối chiếu bản dịch từng dòng hoặc xác nhận quyền dùng đầy đủ của bản dẫn xuất.

**VNHSGE:** [card tại revision](https://huggingface.co/datasets/Elfsong/vnhsge-v/blob/b26ecb66cc1210ece56668aaa6dcf175aa4dd6b2/README.md) khai Mathematics/test có 250 dòng; id/question/choice/explanation/subject/year/file_name dạng string, image_question/image_answer dạng image. File được chọn `Mathematics/test-00000-of-00001.parquet` có metadata kích thước 20.818.977 byte, gồm raw image payload; snapshot không phải tập text-only sau lọc. Card chỉ YAML, không có license hoặc attribution nguồn gốc chi tiết; trạng thái unknown.

**MATH:** [card tại revision](https://huggingface.co/datasets/EleutherAI/hendrycks_math/blob/21a5633873b6a120296cce3e2df9d5550074f4a3/README.md) khai MIT và dẫn Hendrycks et al., NeurIPS 2021, nguồn hendrycks/math. Bốn trường problem/level/type/solution đều được card khai string. Train theo chủ đề: algebra 1.744, counting_and_probability 771, geometry 870, intermediate_algebra 1.295, number_theory 869, prealgebra 1.205, precalculus 746; tổng 7.500. Giữ toàn train trước lọc level/hình; không tải test hoặc dịch đề trong đợt này. [LICENSE upstream tại commit](https://github.com/hendrycks/math/blob/985bdc1696e88e8643f081a0ff4719da39f2ae2a/LICENSE) có văn bản MIT; repo mô tả chứa loader/evaluation, nên không biến license repo thành kết luận pháp lý cho mọi bài toán. Không có ID native trong schema HF; tên file JSON gốc của từng bài chưa được đối chiếu.

## Artifact và giới hạn

[Discovery JSON](../../../data/processed/audits/2026-11-29/205413-954326-source-snapshots/source-discovery.json) lưu UTC, pinned metadata/card URLs, card hash/raw, selected file size/blob/LFS hash, schema/card count và hai upstream ref/license hash. Tổng byte trong JSON chỉ là kích thước do metadata khai, không phải byte đo tải trong task này. Tất cả bốn repo có API metadata báo public, không gated; đây không phải xác minh quyền phát hành.

Nguồn được truy cập công khai bằng requests không token; không đọc key/auth/.env, không sửa code/config/index/progress/dataset hoặc Git. Curator chịu trách nhiệm tải immutable payload, đo count/schema/hash và kiểm tái sử dụng; parent tích hợp kết quả vào report. Chưa chứng minh nội dung toán hoặc bản dịch đúng, chưa sửa gold, khử trùng hoặc chia split.
