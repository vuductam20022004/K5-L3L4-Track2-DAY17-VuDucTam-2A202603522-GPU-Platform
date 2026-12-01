# S1 — Baseline và kế hoạch tối ưu

> Vũ Đức Tâm — MSSV 2A202603522.

## 1. Phạm vi hiện tại và bằng chứng

Hiện có một tag duy nhất: **`baseline`**. Chưa thay đổi pipeline để tối ưu, chưa có lượt tối ưu và chưa export tag tốt nhất thành `results/s1.json`.

- [Benchmark baseline](../../results/s1/bench_baseline.json): cấu hình, train, inference và guard tính đúng.
- [Profile baseline summary](../../results/s1/profile_baseline_summary.json): median thời gian chờ dữ liệu và nhóm truyền/tính toán.
- [Stack GPU](STACK.md): môi trường thực thi và tương thích.
- Trace có tại `results/s1/trace_baseline.json` trên máy local; trace lớn và checkpoint `.pt` được Git bỏ qua theo cấu hình repo.

Thời điểm ghi trong JSON, quy đổi GMT+7: baseline ngày 01/12/2026 lúc 19:32:45; profile lúc 19:33:48.

## 2. Cấu hình baseline

| Thông số | Giá trị |
|---|---:|
| GPU | NVIDIA GeForce RTX 2050 |
| Kích thước ảnh đầu vào model | 64×64 |
| `BATCH_SIZE` | 16 |
| `INFER_BATCH` | 16 |
| `NUM_WORKERS` | 0 |
| Dữ liệu train / test | 10.000 / 2.000 ảnh |
| Số bước train | 625 |
| `pipeline_sha` trong benchmark, 16 ký tự đầu | `39106c29a962b173` |

Hash của `lab/s1/pipeline.py` hiện tại khớp hash trong benchmark. Mã nguồn đang ở trạng thái đã dùng để đo baseline.

## 3. Kết quả baseline

| Chỉ số | Giá trị | Trường nguồn |
|---|---:|---|
| Thời gian một epoch train | 17,220343 s | `train.epoch_s` |
| Throughput train | 580,708519 ảnh/s | `train.img_s` |
| Loss trung bình 20% bước cuối | 1,825462 | `train.loss_tail_mean` |
| Throughput inference | 1.648,286894 ảnh/s | `infer.img_s` |
| p50 theo batch inference | 4,138700 ms | `infer.p50_ms` |
| p95 theo batch inference | 6,764590 ms | `infer.p95_ms` |
| Cold start theo phạm vi benchmark | 0,187098 s | `infer.cold_start_s` |
| Agreement với tham chiếu FP32 | 1,000000, tức 100% | `infer.agreement` |
| Thiết bị hợp lệ / agreement đạt guard | `valid: true`, `agreement_ok: true` | Benchmark baseline |

Baseline là mốc **1,00×** cho cả throughput train và inference. Agreement so sánh dự đoán với bản FP32 dùng cùng trọng số, không phải accuracy so với nhãn test.

Theo [harness benchmark](../../lab/s1/bench.py), throughput inference tính trên toàn lượt đo, còn latency theo batch được bấm giờ quanh `infer_step` sau khi chuyển đầu vào lên GPU và đồng bộ. Vì vậy p95 trên không phải p95 toàn bộ request của một dịch vụ.

Cold start được bấm giờ từ lúc dựng model, nạp state đã đọc vào CPU, chuẩn bị model và xử lý batch đầu. Việc đọc checkpoint từ đĩa xảy ra trước vùng đo này; không diễn giải 0,187098 s là toàn bộ thời gian khởi động một máy hay pod.

## 4. Quan sát profile trước khi sửa

| Nhóm thời gian | Median mỗi bước | Trường nguồn |
|---|---:|---|
| Chờ dữ liệu | 17,232800 ms | `data_wait_ms` |
| Chuyển dữ liệu và tính toán | 42,110300 ms | `compute_ms` |

Nếu lấy tổng hai median làm mốc so sánh thô, phần chờ dữ liệu chiếm khoảng **29,04%**, nhóm còn lại khoảng **70,96%**. Đây không phải phép phân rã chính xác tổng wall time của benchmark: tổng các median không nhất thiết bằng median của tổng, và profiler có overhead cùng vòng lặp đồng bộ riêng.

Quan sát trong code baseline:

- `NUM_WORKERS = 0`: DataLoader lấy dữ liệu trong process chính.
- `ParcelImages.__getitem__` thực hiện PIL resize 32×32 lên 64×64, chuyển tensor và normalize trên CPU.
- Nhóm 42,110300 ms của profiler gộp truyền CPU–GPU, forward, backward, optimizer và đồng bộ; chưa tách đủ để quy toàn bộ thời gian này cho tính toán GPU.

**Chẩn đoán sơ bộ:** thời gian chờ dữ liệu đáng kể và khâu chuẩn bị ảnh trên CPU là một ứng viên cần thử nghiệm. Chưa có cơ sở kết luận đây là nút thắt duy nhất, hoặc tăng worker chắc chắn cải thiện hiệu năng.

## 5. Giả thuyết H1, ghi trước thay đổi

**Giả thuyết được đề xuất để kiểm chứng:** dùng hai DataLoader worker có thể chuẩn bị batch trước và giảm chờ dữ liệu so với process chính làm toàn bộ tiền xử lý.

| Nội dung | Kế hoạch |
|---|---|
| Một yếu tố sẽ thay đổi | `NUM_WORKERS`: 0 → 2 trong `lab/s1/pipeline.py` |
| Giữ nguyên | Model, dữ liệu, kích thước ảnh, optimizer, batch train/inference, precision và các yếu tố khác |
| Tag dự kiến | `workers2` |
| Kết quả mong kiểm tra | Throughput train/inference, p95, cold start, loss và agreement so với baseline |
| Khả năng không có lợi | Chi phí spawn và giao tiếp process trên Windows có thể lớn hơn lợi ích tiền xử lý song song, nhất là với dữ liệu nhỏ |
| Trạng thái | Chưa sửa code và chưa chạy thí nghiệm này |


Sau khi lưu mốc baseline và được học viên duyệt, chỉ thay đúng yếu tố trên rồi chạy:

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe run.py s1 bench --tag workers2
.\.venv\Scripts\python.exe run.py s1 report
```

Sau phép đo, bổ sung kết quả thực tế theo mạch: **quan sát trước sửa → thay đổi → số trước/sau → diễn giải**. Throughput speed-up tính bằng `img_s` của tag mới chia `img_s` baseline. Kiểm tra agreement ≥98%, loss và tính hợp lệ trước khi chọn lượt tốt nhất.

## 6. Các yêu cầu CP2 còn lại

- Thực hiện ít nhất ba lượt tối ưu hợp lệ, mỗi lượt thay một yếu tố và có tag/commit tương ứng.
- Giữ bằng chứng và giải thích ít nhất một thay đổi không giúp ích theo yêu cầu lab; kết luận phải dựa trên phép đo thật, không bịa một lượt kém hiệu quả để hoàn thành yêu cầu.
- So sánh, tự giải thích các lượt đo, chọn tag phù hợp rồi export `results/s1.json`.
- Giữ nguyên raw JSON, baseline, timestamp, hash và code tương ứng từng tag; không ghi đè baseline để thay kết quả cũ.
