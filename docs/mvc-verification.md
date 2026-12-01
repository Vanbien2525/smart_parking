# Đối chiếu trước và sau khi tách MVC

Mốc trước khi di chuyển mã là commit `5538cd5b3d8f7a3e20cb1aa56d567d1188385b0b`. Cả 33 trường hợp bên dưới đã đạt trên phiên bản gốc và trên cây module mới. [Hợp đồng TCP](../tests/integration/tcp_contract.json) ghi 92 action, quyền truy cập, cờ thao tác ghi, yêu cầu xác thực và bốn sự kiện push lấy từ phiên bản gốc.

## Nghiệm thu tích hợp

[Bài kiểm thử PostgreSQL và TCP](../tests/integration/test_postgres_workflows.py) mở hai tiến trình Server và Client, sử dụng database và thư mục storage riêng. Các tài khoản thử nghiệm thực hiện thông báo khẩn/ACK, đăng ký xe, duyệt xe và gán chỗ, xe vào, xe ra và thanh toán hóa đơn. Bài kiểm thử cũng khởi động lại Server, kiểm tra ảnh và trạng thái xe, thu hồi phiên và đăng nhập lại. [Cách chạy](../README.md#kiểm-tra).

Bộ test của Ny kiểm tra xử lý kết quả OCR và các màn hình trực cổng. Hệ điều hành không cung cấp thiết bị video đầu vào cho phiên kiểm thử. Nhận diện biển số qua webcam thật cần kiểm tra trên máy demo.

## Các trường hợp hồi quy đã đạt

### core_network

[test_leader_core.py](../modules/core_network/tests/test_leader_core.py)

- `test_01_framing_20_large_base64_packets`
- `test_02_validators_and_base64_save`
- `test_03_concurrent_request_response_and_server_push`
- `test_04_session_manager_admin_rbac_and_reaper`
- `test_05_state_store_persistence_and_file_logger`
- `test_06_otp_service_4_steps_and_cooldown`
- `test_07_monitor_admin_handler_1_1_and_4_2_to_4_4`
- `test_08_ui_dashboard_and_admin_read_only_views`
- `test_09_socket_server_graceful_stop_no_deadlock`
- `test_10_separate_manager_and_admin_windows`

### auth_infra_billing

[test_hau_db_auth_billing.py](../modules/auth_infra_billing/tests/test_hau_db_auth_billing.py)

- `test_01_schema_sql_18_tables_28_fks_and_seed_data`
- `test_02_auth_login_change_password_profile_and_admin_readonly`
- `test_03_otp_4_steps_and_revoke_sessions`
- `test_04_hr_create_resident_auto_upsert_can_ho_and_lock`
- `test_05_hr_staff_crud_and_lock`
- `test_06_infra_zone_slot_constraints_and_pricing`
- `test_07_monthly_billing_formula_and_workflow_06_branches`
- `test_08_ui_offscreen_all_hau_views_and_portals`

### monitoring_notify_stats

[test_minh_notify_stats_3d.py](../modules/monitoring_notify_stats/tests/test_minh_notify_stats_3d.py)

- `test_01_workflow_01_draft_publish_push_retry_ack_and_read`
- `test_02_monitor_active_available_occupied_and_overview_map`
- `test_03_stats_and_history_with_images`
- `test_04_parking_3d_scene_widget_12_slots_and_offscreen_render`
- `test_05_ui_offscreen_main_window_and_all_minh_views`

### vehicle_slots

[test_vehicle_slots.py](../modules/vehicle_slots/tests/test_vehicle_slots.py)

- `test_01_workflow_02_05_register_cavet_approve_and_reject`
- `test_02_edit_and_stop_vehicle_safety`
- `test_03_quota_limit_and_extra_slot_workflow`
- `test_04_revoke_safety_and_admin_rbac`
- `test_05_resident_lookup_and_all_ui_offscreen`

### gate_ai_ocr

[test_gate_ai.py](../modules/gate_ai_ocr/tests/test_gate_ai.py)

- `test_01_ocr_post_process_and_hybrid_recognizer`
- `test_02_workflow03_04_resident_entry_antipassback_and_exit`
- `test_03_workflow03_04_visitor_ticketless_fee_and_shift_revenue`
- `test_04_staff_lookup_and_rbac_permissions`
- `test_05_offscreen_ui_views_and_mainwindow_staff`
