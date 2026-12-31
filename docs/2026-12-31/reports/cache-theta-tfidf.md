# Cache θ, router TF-IDF và phân tích loại lỗi (31/12/2026)

## Cache bge-m3 (`report/results/cache-bge-m3-20261230/`)
100 paraphrase do Groq flash sinh (chưa người duyệt), 77 giữ nguyên bộ số; 93 cặp đổi số bị number guard chặn hết nên không ràng buộc θ. Phép thử 3.000 cặp train/val khác group nhưng trùng bộ số (`same_numbers_hard_negatives.json`):

| θ | Cặp vượt ngưỡng | Paraphrase nhận ra |
|---|---|---|
| 0,80 | 23 | 75/77 |
| 0,90 | 5 | 53/77 |
| 0,95 | 5 | 28/77 |

Quyết định: giữ θ = 0,95 (mặc định), KHÔNG dùng θ=0,8 script tự chọn. Một số cặp vượt ngưỡng thực chất trùng câu; vẫn có cặp khác đáp án (thứ tự đơn vị đo, 0,996) nên cache ngữ nghĩa còn rủi ro trả nhầm. Latency: embed p50 137 ms / p95 226 ms CPU (không đạt <50 ms), tra cứu ~0,04 ms.

## TF-IDF + LR (`report/results/tfidf-router-val-20261231/`)
724 nhãn train diagnostic, val 480; C=0,01 chọn trên val (lạc quan). AUC local 0,643, flash 0,537 (23 âm), pro 0,462 (n=23). APGR/CPT chỉ trên 23 dòng đủ nhãn nên không có ý nghĩa; cost null. Kém PhoBERT ở local (0,705).

## Loại lỗi, 2 so 3 tầng (`report/results/error-tiers-val-20261231/`)
475 ID val, τ=0,43: 3 tầng under 128 / over 42 / đúng 295; 2 tầng under 11 / over 6 / đúng 448; 10 nhãn 3 unknown. Chi phí và độ nhạy giá: null (record val thiếu token).
