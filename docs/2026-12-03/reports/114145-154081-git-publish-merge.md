# GIT-02 — push và merge main đã xác minh

Run `114145-154081-git-publish-merge`, ngày 2026-12-03, múi giờ `Asia/Ho_Chi_Minh`. **DONE** trong phạm vi người dùng yêu cầu push/merge và dùng tài khoản **Thanh-xyz**. Repo `Thanh-xyz/pear`; PR #4 đã merge nhánh `data/math-gold-batch02` vào `main`.

[Progress](../../templates/progress.md) · [Next steps](../../templates/next-steps.md) · [Plan](../../templates/plans/git-publication.md).

## Kết quả Git đã chạy

| Mốc | Kết quả đã xác minh |
|---|---|
| Account | Thanh-xyz; quyền ADMIN; push dry-run đạt |
| Main trước publication | `45106196ff6150b6878563a615c5a1d489357259`; tree bằng base HEAD cũ |
| Content commit | `dff6b0d2bc8463648a89930c8587ada7979ebc2c` — 133 file, 3.366.493 byte được stage tường minh |
| PR head sau metadata | `eb55f5b7be96daf9fc4b112bbd9a7b9e7fd5dd03` |
| Pull request | #4, base `main`, non-draft, mergeable/CLEAN trước merge |
| Merge commit | `e009dce7e8cb71b6d0fd2f05a928c03f1543f676` |
| Thời điểm merge Việt Nam | `2026-12-03T11:48:18+07:00` |
| Đồng bộ local | `main` fast-forward tới merge commit, khớp remote tại checkpoint sau merge; content/PR head là ancestor |

Đã push nhánh và merge bằng quy trình PR bình thường, dùng `--match-head-commit`; không force push, admin bypass, reset/revert/clean hoặc xóa nhánh nguồn. Report/templates bàn giao sau merge được commit và push riêng; SHA cuối cùng và kết quả remote/working tree nằm trong `handoff-checks.json` của run này.

## Kiểm chứng

- Precommit: **133 file**, secret scan **0 findings**, forbidden paths **0**, **1.170 local links / 0 broken**, `git diff --check` đạt. Blob trong index khớp file làm việc.
- Metadata trước merge: **6 file tài liệu**, **167 local links / 0 broken**; scan secret và diff đạt. Một khoảng trắng cuối dòng trong checkpoint report khiến lượt diff check đầu tiên FAIL; đã sửa đúng dòng trước khi stage/commit, không đổi code.
- Test evidence thực có sẵn: `.venv/bin/python -m pytest -q`, **652 passed in 5.98s**, exit 0 tại `data/processed/audits/2026-12-03/110517-348223-local-offline-microbatch/tests-full.json`. Đợt Git không chạy lại suite vì **60 hash code/config/test/requirements không đổi**.
- Hash read-only: baseline **220 file** cùng **7 analysis overrides**, hợp nhất thành **222 file**; **0 missing / 0 drift**, gồm dataset và manifest V2. Không sửa dữ liệu để làm khớp hash.
- GitHub không trả về status checks cho PR này; không báo CI PASS. Kết quả kiểm local được ghi độc lập.
- Kiểm tra cuối tài liệu, secret, ancestry, remote refs và clean working tree được ghi trong `data/processed/audits/2026-12-03/114145-154081-git-publish-merge/handoff-checks.json`.

## Phạm vi và giới hạn

Nội dung publish gồm registry/data QA, metrics/label join, baseline offline, strict-output-v2 grader, run guards, notebooks đã lưu output và báo cáo. Các file chính gồm `src/labeling.py`, `src/metrics.py`, `src/baselines.py`, `src/grader_audit.py`, `src/run_limits.py`, `scripts/run_models.py`, `tests/test_run_receipt_pending.py`, notebooks 07–18 và bộ tracking trong `docs/templates/`.

Đợt Git gọi **0 model / 0 API trả phí**. Dataset/response/audit artifacts sinh local tiếp tục được ignore; `.env`, `.venv`, raw/interim/processed/responses không được force-add. Các link local tới artifacts chỉ mở được khi có artifacts trên máy; clone mới không tự có dữ liệu đó. Secret scan dùng giá trị key chỉ trong bộ nhớ, không in hoặc ghi chúng vào report/log/commit.

Nghiên cứu giữ nguyên trạng thái: DATA V2 **2.995 rows**; microbatch **6 response local thật**, assistant self-review **3 correct / 3 incorrect**; raw join **4 gradeable / 30**, labels **0 assigned / 30 unknown**. Đây chưa phải pilot ba tầng hoặc benchmark model. Ưu tiên tiếp trong next-steps là **LABEL-01-MANUAL-OVERLAY**, chỉ offline; không tự mở generation hoặc nới cap.

## Bằng chứng của run

Artifact directory: `data/processed/audits/2026-12-03/114145-154081-git-publish-merge/`.

- `authentication-preflight.json`, `push-content-verification.json`: identity/quyền và remote nhánh nguồn.
- `precommit-checks.json`, `staged-manifest.json`, `validated-code-hashes.json`: scope/secret/link/hash/index.
- `metadata-precheck-recovery.json`, `pr-metadata-checks.json`: lỗi whitespace đã sửa và checks trước metadata commit.
- `pull-request.json`, `pr-merge-readiness.json`, `merge-command.json`, `merge-verification.json`, `main-sync.json`: PR, merge và đồng bộ main.
- `immutable-hash-verification.json`, `handoff-checks.json`, `session.json`: hash bất biến và bàn giao cuối.

## Trace kiểm tra bàn giao

Kiểm tra read-back metadata sau merge từng FAIL vì dashboard/progress chưa nêu tường minh ID task nghiên cứu tiếp, dù next-steps đã đúng. Đã thêm ID `LABEL-01-MANUAL-OVERLAY` vào checkpoint chung, kiểm lại trạng thái TODO; chưa stage/commit tại thời điểm lỗi. Không đổi code/dữ liệu hoặc chạy lại Git merge.
