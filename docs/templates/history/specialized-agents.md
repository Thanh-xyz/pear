# Kế hoạch: bộ agent và subagent chuyên biệt

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

- Ngày: 29/11/2026, Asia/Ho_Chi_Minh.
- Trạng thái: hoàn thành phạm vi cấu hình/validator và kiểm runtime giới hạn; tiếp nối và chốt ngày 29/11. [Báo cáo](../../2026-11-29/reports/204336-147846-agent-team-handoff.md).
- Phạm vi: cấu hình project-scoped Codex agents, hợp đồng giao việc/bàn giao, giới hạn song song và kiểm tra cấu hình. Không tải dataset, gọi API benchmark, sửa gold hoặc làm Git trong đợt này.
- Tiếp nối: [quy chuẩn phiên](../../WORKFLOW.md), [kế hoạch dữ liệu](../plans/data-pipeline.md), [bàn giao trước](../../2026-11-29/reports/131151-132211-session-handoff.md).
- Môi trường đã kiểm: codex-cli 0.171.0; agent tools hiện có; chưa có `.codex/` của project trước đợt này.

## Thiết kế

Agent chính của phiên làm coordinator. Tám custom subagent: source_curator, data_engineer, math_reviewer, notebook_analyst, model_engineer, qa_reviewer, research_reader và report_writer. Mỗi vai trò có phạm vi hẹp, ownership rõ và report theo bằng chứng.

Dùng standalone TOML ở `.codex/agents/`; kế thừa model/effort/provider từ parent. Không copy provider/key vào config. Tối đa 3 subagent mở cùng lúc ngoài parent. Không tự spawn tiếp hoặc lập vòng lặp/daemon. Quyền sandbox/approval kế thừa parent; không tuyên bố instructions tạo deny-read hoặc sandbox riêng.

## Các bước

| Bước | Bàn giao | Trạng thái |
|---|---|---|
| 1 | Đọc tài liệu chính thức và kiểm CLI hiện tại | đã làm |
| 2 | Hai review song song: ranh giới dữ liệu và quyền/working tree | đã có kết quả; không sửa dữ liệu/code |
| 3 | Tạo config + 8 role TOML và hướng dẫn điều phối | đã có đủ; phiên tiếp nối đã đọc lại |
| 4 | Validator và test; kiểm parser/discovery bằng Codex cài trên máy | hoàn thành: 37 test agent, 147 test toàn bộ; config/read nạp đủ 8 registration, project layer không bị tắt |
| 5 | Review độc lập cấu hình vừa tạo, cập nhật report/index/progress | hoàn thành: qa_reviewer chạy native, read-back PASS cho 6 reproducer; đã có report/index/progress |

## Bổ sung khi tiếp nối phiên

- Giữ nguyên tám role, model/provider và mọi thay đổi local từ phiên trước. Chỉ hoàn thiện validator, test và tài liệu điều phối/bàn giao.
- Review dùng một custom `qa_reviewer` đã có trong runtime, chỉ đọc; coordinator sở hữu việc sửa file và chạy test. Không khởi chạy tám vai trò cùng lúc. Đây là lời gọi model của runtime Codex theo nhiệm vụ tạo/kiểm agent; không gọi API inference/benchmark của project.
- Bổ sung hồi quy cho registration trỏ nhầm role, kiểu depth boolean/float, metadata chứa credential-like literal và đường dẫn lỗi/symlink. Kiểm tĩnh vẫn không tự nhận là bằng chứng runtime.
- Kiểm CLI: `codex-cli 0.171.0`; startup mặc định thành công, `config/read` trả project layer và đủ tám registration. Strict mode báo lỗi ở config ngoài project; không sửa global config hoặc trust.
- Dữ liệu trước kiểm: 2.096 câu, SHA-256 `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3`; kiểm lại hash trước bàn giao. Không cần chạy lại notebook/audit cho đợt cấu hình này.
- Bàn giao xác nhận hash dữ liệu không đổi. Chưa chạy workload chuyên môn của cả tám role hoặc kiểm tải đồng thời/daemon; đây không phải tiêu chí hoàn thành đợt cấu hình.

## Tiêu chí đạt

- Mỗi role có name/description/developer_instructions, không trùng tên; không đặt model/provider/credential hay override sandbox/approval trong file role.
- Một file chỉ có một writer; reviewer độc lập; root giữ config/index/progress và Git.
- Giao việc có input/hash, file được ghi, artifact riêng, giới hạn, điều kiện dừng và tiêu chí đạt.
- Phân biệt đã cấu hình/CLI nhận config/agent thực sự chạy. Job nền hữu hạn trong runtime Codex; không cài dịch vụ cron/daemon 24/7.
- Có kết quả test và read-back, không mất thay đổi local, không commit/push/merge.
