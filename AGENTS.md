# Quy ước bắt buộc cho các phiên làm việc

## Bắt đầu phiên

1. Đọc `docs/WORKFLOW.md` và `docs/README.md`.
2. Đọc `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md`, checklist trong `docs/templates/weeks/` liên quan và report bàn giao cuối cùng. Templates là trạng thái hiện hành dùng chung, không tìm tiến độ trong thư mục ngày.
3. Kiểm `git status --short --branch`; bảo toàn thay đổi có sẵn, không tự reset/revert/clean.
4. Nêu mục tiêu/phạm vi; tiếp tục đúng ưu tiên từ plan, không lặp lại việc đã hoàn tất.

## Tổ chức và báo cáo

- Kế hoạch, tiến độ, nhiệm vụ, checklist tuần và notes chung đặt cố định trong `docs/templates/`: `README.md`, `progress.md`, `next-steps.md`, `project.md`, `weeks/`, `notes/`.
- Ngoài cùng chỉ giữ bốn file dùng chung trên; plan chi tiết vào `plans/`, mẫu soạn thảo vào `forms/`, checklist chuyên môn vào `checklists/`, snapshot cũ vào `history/`.
- `docs/YYYY-MM-DD/` theo ngày Việt Nam (`Asia/Ho_Chi_Minh`) chỉ có `reports/` và README liệt kê báo cáo các đợt đã thực hiện. Không tạo plan/progress/notes hoặc backlog theo ngày.
- Dùng mẫu ở `docs/templates/`. Report tự động dùng `src.reporting.new_report_run`, có giờ trong tên và không ghi đè lần trước.
- **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần, FAIL, BLOCKED hoặc kết quả subagent; không đợi cuối phiên/cuối tuần. Coordinator cập nhật `docs/templates/progress.md`, `docs/templates/next-steps.md`, checklist tuần liên quan và dashboard khi cần; kèm số liệu/phạm vi, bằng chứng/report/artifact, việc còn dở.
- Kết thúc mỗi đợt: ghi report điều đã thực chạy, cập nhật chỉ mục report và templates; đọc lại để khớp nhau rồi trả lời kết quả, kiểm chứng, giới hạn, file thay đổi, bước tiếp và Git. Chưa cập nhật templates thì chưa bàn giao xong.
- Tách việc đã xác minh với ước tính, mục tiêu và phần chưa làm. Không đánh dấu xong chỉ vì có khung code/test pass.

## Dữ liệu và notebook

- Dùng pandas; notebook `.ipynb` là giao diện chính, logic dùng chung với CLI.
- Notebook phải Run All từ kernel sạch, lưu output đã kiểm, có seed/hash, bảng/biểu đồ đọc được; mẫu tự chọn mặc định `not_reviewed`.
- Giữ snapshot nguồn và provenance/revision/license/hash; ID/gold dạng chuỗi, giữ ý nghĩa ký hiệu toán.
- Sửa/loại mẫu phải có ID, hash trước sửa, lý do, trước/sau và bằng chứng; chưa rõ đưa vào review.
- Xử lý trùng/gold mâu thuẫn trước split; cùng nhóm bài không được nằm ở nhiều split của bản đã chốt.
- Báo số dòng và số findings riêng, phân bố nguồn/split, sửa/loại/quarantine và version/hash. Không suy chất lượng toàn bộ từ kiểm schema hoặc mẫu nhỏ.
- Phân biệt câu hỏi với nhãn routing. Response thiếu/lỗi không phải model sai hay nhãn 3.

## Key và model

- Key thật chỉ ở `.env`/môi trường, không có trong `.env.example`, report, notebook/log/commit. Không in secret hoặc dump môi trường.
- Không lấy token xác thực nội bộ Codex/ChatGPT để thay API key. Provider riêng dùng đúng endpoint và API key của chính provider.
- Tách cấu hình/key-loaded, catalog, inference và benchmark; giá/usage chưa xác minh phải ghi `unknown`/`null`, không phải 0.
- Model tham chiếu không tự thay ba tầng hoặc định nghĩa nhãn hiện tại.

## Bàn giao và Git

- Test phù hợp, `git diff --check`, kiểm link và hash read-only trước bàn giao. Không lặp test khi chỉ đổi prose trừ khi có lý do.
- Giai đoạn hiện tại chỉ làm local. Chỉ commit/push/merge khi người dùng yêu cầu lại; không xin phép lại cho thao tác local trong phạm vi đã được giao.

## Agent và subagent

- Mọi subagent phải đọc `AGENTS.md`, `docs/WORKFLOW.md`, `docs/AGENT_TEAM.md`, `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md` và tuần được giao. Dùng role trong `.codex/agents/` và mẫu task/result trong `docs/templates/`.
- Sau mỗi kết quả, subagent gửi `templates_delta` gồm task_id/tuần, trạng thái trước-sau, việc đạt/chưa đạt, số liệu/phạm vi và bằng chứng/hash. Coordinator kiểm rồi cập nhật templates ngay; các file tracking chung mặc định chỉ coordinator ghi, reviewer vẫn read-only.
- Chỉ delegate khi người dùng yêu cầu hoặc plan/instructions áp dụng yêu cầu. Coordinator giữ ownership, tích hợp và kết luận; tối đa 3 subagent ngoài parent, không tự spawn thêm tầng con.
- Mỗi file có một writer; reviewer chỉ đọc và trả bằng chứng. Quyền thực tế kế thừa parent, không coi instructions là sandbox riêng.
- **Điều phối tự động bằng Antigravity CLI (`agy`):** Phiên Antigravity CLI tại repo này đóng vai trò Coordinator. Khi người dùng gửi yêu cầu bằng ngôn ngữ tự nhiên, Coordinator tự động phân loại:
  - Tác vụ nhẹ 1–2 bước / hỏi đáp / cập nhật `docs/templates/` → Coordinator làm trực tiếp.
  - Tác vụ chuyên môn, đa bước hoặc cần review độc lập → tự động kích hoạt skill `.agents/skills/codex-worker-dispatch/SKILL.md` (và các skill liên quan như `agy-customizations` khi cần), tra cứu định tuyến bằng `python3 scripts/run_worker.py --route "<yêu cầu>"` / `--catalog`, thông báo ngắn role/skill đã chọn rồi chạy tối đa 3 worker song song qua `scripts/run_worker.py` (đọc cấu hình `WORKER_*` từ `.env`, tách biệt hoàn toàn với 3 tầng model của bài toán NLP).
