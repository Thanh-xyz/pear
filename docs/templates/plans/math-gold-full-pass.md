# DATA-05 — rà hết 816 gold còn lại

**Trạng thái: DONE trong phạm vi census self-review.** Run `145009-472695-math-gold-full-pass`, input `142549-300382-math-gold-batch03`.

- Người dùng yêu cầu rà hết một lượt. Queue là toàn bộ816 MATH `not_reviewed` của input, theo chuỗi ID; không sampling/quota28/lịch strata và không dừng chờ sau checkpoint.
- Đã lưu đáp án/lập luận/hash rồi đối chiếu gold. ID1161 có pre-exposure được ghi context-aware;self-review không thay independent/human review.
- Đã hoàn tất816/816:812 giữ gold,3fixgold,1quarantine;11findings/11ID gồm7NOTE. Cộng84 trước là đủ900ID input đã rà. Hai case unresolved ngoài selected gồm1026 mới và627 cũ.
- Giữ input split của2.995 ID còn lại;0IDthêm,1IDquarantine. Bản cuốiMATH899 reviewed/0pending;quota900 thiếu1,không tự dịch bù hoặc ép đổi gold để release.

| Bước | Trạng thái | Bằng chứng |
|---|---|---|
| Pin input/hash vàqueue816 | DONE | review-queue.jsonl/input hashes |
| Giải/đối chiếu đủ816,checkpoint theoID | DONE | gold-reviews.jsonl,15seals |
| Tích hợp quyết định và kiểm bản cuối | DONE | registry1036,nativeverify PASS,0common split changes |
| Notebook09 cleanRunAll/visualQA/report/templates/hash/link/Git | DONE | 0errors,9.471s,visualQA PASS,537links/0broken,handoff PASS |

[Report](../../2026-11-30/reports/145009-472695-math-gold-full-pass.md) · [Notebook09](../../../notebooks/09_math_source_gold_full_pass.ipynb) · [Tiến độ](../progress.md) · [Follow-up/quota](../next-steps.md) · [Handoff](../../../data/processed/audits/2026-11-30/145009-472695-math-gold-full-pass/handoff-checks.json).

Giới hạn còn lại:review độc lập/human0,semantic_quality not_certified. DATA-05 census DONE;DATA-05-FOLLOWUP/DATA-04 quota vàtuần1 PARTIAL. Chỉ local,khôngstage/commit/push/merge;khôngAPI/Ollama/nhãn,usage/cost unknown/null.
