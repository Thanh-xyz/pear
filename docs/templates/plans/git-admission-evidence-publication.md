# GIT-05 — publish và merge admission evidence

Task GIT-05, tuần02; run `215104-494415-git-admission-evidence-publish`. Người dùng đã yêu cầu “push và merge rồi tiếp tục”; cho phép commit/push/PR/merge batch hiện hành.

Phạm vi: bảo toàn và publish thay đổi sau PR#6 (auxiliary guard, grader-v3, immutable NEXT packet/launcher/quota evidence, Notebook28–35, reports/tracking); không đưa .env/ignored data/provider raw/tokenizer assets lên Git. Model generation không nằm trong publication. Coordinator sở hữu Git/tracking/report; QA reviewer chỉ đọc; model engineer khảo sát task offline có thể tiếp tục khi provider proof còn blocked.

1. Identity/remote/defaultbranch/upstream check, bảo toàn edits.
2. Hash-backed reuse full1094PASS khi91runtime/config/tests không đổi; targeted documentation/link/diff/secret/index checks; independent QA publication.
3. Branch riêng, commit phạm vi đã kiểm, push, PR reviewable, kiểm head/base/checks rồi merge khôngforce/adminbypass.
4. Đồng bộ main và publish checkpoint trong chính PR nếu còn mở; hậu merge chỉ ghi trạng thái local khi cần, không dựng vòng PR chỉ vì biết mergeSHA.
5. Tiếp task offline khả thi từ taskboard; giữ PROVIDER-ATTESTATION blocked, không lặp metadata hoặc tự inference.

Trạng thái DONE. [Report](../../2026-12-06/reports/215104-494415-git-admission-evidence-publish.md).

Publication: contentf7633ff đãpush/PR#7OPEN. Full1094PASS, freshlauncherexport69PASS/1optionalSKIP. Coordinatorđóngfixturefinding; independentfinalrecheck unavailable đãghi rõ.

PR#7 MERGED/merge2aee1fd, main đãđồngbộ;91testedcodehashes khớp. Tiếp diagnosticEDA offline.
