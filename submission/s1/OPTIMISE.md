# S1 — Baseline và kết quả thử nghiệm H1–H2

> Vũ Đức Tâm — MSSV 2A202603522.

## 1. Phạm vi hiện tại và bằng chứng

Hiện có ba tag: **`baseline`**, **`workers2`** và **`infer64`**. Đã có hai lượt thử hợp lệ ngoài baseline: H1 đổi số worker, H2 đổi batch inference so với đối chứng baseline. Chưa export tag tốt nhất thành `results/s1.json`.

- [Benchmark baseline](../../results/s1/bench_baseline.json): cấu hình, train, inference và guard tính đúng.
- [Profile baseline summary](../../results/s1/profile_baseline_summary.json): median thời gian chờ dữ liệu và nhóm truyền/tính toán.
- [Benchmark workers2](../../results/s1/bench_workers2.json): kết quả train/inference của H1.
- [Profile workers2 summary](../../results/s1/profile_workers2_summary.json): kiểm tra thay đổi thời gian chờ dữ liệu.
- [Benchmark infer64](../../results/s1/bench_infer64.json): kết quả H2 với batch inference 64 và worker 0.
- [Stack GPU](STACK.md): môi trường thực thi và tương thích.
- Trace của hai tag có tại `results/s1/trace_baseline.json` và `results/s1/trace_workers2.json` trên máy local; trace lớn và checkpoint `.pt` được Git bỏ qua theo cấu hình repo.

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

Cấu hình baseline được giữ trong commit `5bc4d62`; H1 có hash `65dcbf5c316b1cb3`, được lưu trong commit `29779ae`. Code hiện tại là H2: `NUM_WORKERS = 0`, `INFER_BATCH = 64`, hash `604becfe4ad73937`, khớp benchmark `infer64`. Raw baseline và các bằng chứng H1 được giữ nguyên.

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

## 5. Giả thuyết H1 đã ghi trước thay đổi

Giả thuyết và kế hoạch dưới đây đã có trong commit baseline `5bc4d62`, trước khi sửa pipeline. Nội dung dự kiến được giữ để đối chiếu với kết quả sau phép đo.

**Giả thuyết được đề xuất để kiểm chứng:** dùng hai DataLoader worker có thể chuẩn bị batch trước và giảm chờ dữ liệu so với process chính làm toàn bộ tiền xử lý.

| Nội dung | Kế hoạch |
|---|---|
| Một yếu tố sẽ thay đổi | `NUM_WORKERS`: 0 → 2 trong `lab/s1/pipeline.py` |
| Giữ nguyên | Model, dữ liệu, kích thước ảnh, optimizer, batch train/inference, precision và các yếu tố khác |
| Tag dự kiến | `workers2` |
| Kết quả mong kiểm tra | Throughput train/inference, p95, cold start, loss và agreement so với baseline |
| Khả năng không có lợi | Chi phí spawn và giao tiếp process trên Windows có thể lớn hơn lợi ích tiền xử lý song song, nhất là với dữ liệu nhỏ |
| Trạng thái hiện tại | Đã chỉ đổi `NUM_WORKERS` từ 0 lên 2; đã chạy benchmark và profile với tag `workers2` |


Sau khi lưu mốc baseline và được học viên duyệt, đã chỉ thay đúng yếu tố trên. Các lệnh đã chạy cho H1:

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe run.py s1 bench --tag workers2
.\.venv\Scripts\python.exe run.py s1 profile --tag workers2
.\.venv\Scripts\python.exe run.py s1 report
```

Profile `workers2` được chạy bổ sung sau benchmark để kiểm tra trực tiếp thời gian chờ dữ liệu. Không ghi đè tag hoặc raw kết quả baseline.

## 6. Kết quả H1 — `workers2`

| Chỉ số | Baseline, 0 worker | H1, 2 worker |
|---|---:|---:|
| Thời gian một epoch train | 17,220343 s | 20,980617 s |
| Throughput train | 580,708519 ảnh/s | 476,630411 ảnh/s |
| Loss trung bình 20% bước cuối | 1,825462 | 1,854797 |
| Throughput inference | 1.648,286894 ảnh/s | 276,358397 ảnh/s |
| p50 theo batch inference | 4,138700 ms | 3,260700 ms |
| p95 theo batch inference | 6,764590 ms | 39,941680 ms |
| Cold start trong phạm vi benchmark | 0,187098 s | 5,901234 s |
| Profile: chờ dữ liệu mỗi bước | 17,232800 ms | 0,468700 ms |
| Profile: nhóm chuyển và tính toán mỗi bước | 42,110300 ms | 37,085800 ms |
| Agreement với tham chiếu FP32 | 100% | 100% |

Các phép so sánh được tính từ giá trị đầy đủ trong JSON, bảng chỉ làm tròn để trình bày:

- Speed-up train = `workers2.train.img_s / baseline.train.img_s` = **0,820774×**, tương ứng throughput giảm **17,92%**.
- Speed-up inference = `workers2.infer.img_s / baseline.infer.img_s` = **0,167664×**, tương ứng throughput giảm **83,23%**.
- Median chờ dữ liệu trong profile giảm **97,28%**.
- Loss phần cuối tăng **1,61%**. Lượt H1 vẫn đạt guard loss công khai: `workers2.loss_tail_mean <= 1.15 × baseline.loss_tail_mean`.
- `valid: true`, train/inference đều chạy trên `cuda`, agreement `1.0` và `agreement_ok: true`; đủ 10.000 ảnh train, 2.000 ảnh test. Đây là lượt hợp lệ về thiết bị và các guard đã kiểm, dù tốc độ không cải thiện.

## 7. Diễn giải và quyết định sau H1

**Quan sát trước sửa → thay đổi → kết quả:** baseline chờ dữ liệu 17,232800 ms mỗi bước; chỉ tăng `NUM_WORKERS` lên 2; profile sau warmup ghi nhận chờ dữ liệu còn 0,468700 ms, nhưng throughput train/inference và p95 đều kém hơn baseline.

Kết quả ủng hộ phần giả thuyết rằng worker có thể giảm chờ batch trong các bước đã ổn định. Tuy nhiên mục tiêu cải thiện hiệu năng toàn lượt không đạt trong phép đo này. P50 inference giảm không đủ để chọn cấu hình, vì throughput và p95 cho thấy kết quả tổng thể kém hơn.

Một cách giải thích phù hợp với cấu hình và cold start tăng từ 0,187098 s lên 5,901234 s là chi phí khởi động process và giao tiếp/cấp batch giữa các process trên Windows. Profile đọc median sau warmup, còn benchmark đo cả epoch hoặc toàn lượt inference; các phạm vi này phản ánh chi phí khác nhau. Nhóm `move+compute` vẫn là khoảng wall time gộp, không phải thời gian GPU bận thuần túy.

Đây là diễn giải có AI hỗ trợ từ số liệu hiện có, không phải phép đo tách riêng từng nguyên nhân. Chưa định lượng phần chênh lệch do startup, IPC, lập lịch CPU/GPU hoặc biến động giữa các lần chạy; không kết luận rằng thêm worker luôn chậm trên mọi máy hay bộ dữ liệu.

**Quyết định tại mốc H1:** không chọn `workers2` làm cấu hình tốt hơn baseline. Đã lưu lượt này cùng code hai worker trong commit `29779ae` làm bằng chứng một thay đổi không giúp ích. Sau đó trả loader về baseline để chuẩn bị H2 theo mục 8; không export `workers2`.

## 8. H2 — Giả thuyết và kế hoạch trước khi sửa

H1 được lưu trong commit `29779ae`. Vì cấu hình hai worker không cải thiện hiệu năng toàn lượt, H2 dùng **baseline** làm đối chứng, không dùng H1 làm đối chứng để quy tác động cho batch.

**Giả thuyết:** tăng batch inference từ 16 lên 64 có thể tận dụng GPU tốt hơn và giảm chi phí gọi model tính trên mỗi ảnh. Đánh đổi có thể là latency của cả batch và mức dùng VRAM tăng. Đây là giả thuyết cần đo, chưa có kết quả H2 khi ghi kế hoạch này.

| Nội dung | Kế hoạch H2 |
|---|---|
| Chuẩn bị đối chứng | Trả `NUM_WORKERS` từ 2 về 0, xác nhận hash code khớp baseline `39106c29a962b173` trước khi đổi batch |
| Một yếu tố thay đổi so với baseline | `INFER_BATCH`: 16 → 64 |
| Giữ nguyên so với baseline | `NUM_WORKERS = 0`, `BATCH_SIZE = 16`, ảnh 64×64, model, optimizer, precision, dữ liệu và harness |
| Tag dự kiến | `infer64` |
| Chỉ số chính | Throughput inference, p50/p95 theo batch, cold start và agreement |
| Kiểm tra train | Chạy benchmark đầy đủ để giữ bằng chứng loss/device; không kỳ vọng tăng tốc train do chỉ đổi batch inference |
| Trạng thái khi ghi giả thuyết | Chưa đổi code hoặc chạy `infer64` |

Việc trả về baseline là bước chuẩn bị đối chứng riêng, không được gán hiệu quả bỏ worker cho việc tăng batch. Khi đánh giá H2 sẽ so `infer64` với `baseline`, và đối chiếu cấu hình để xác nhận chỉ khác batch inference.

## 9. Thực hiện và kết quả H2 — `infer64`

Đã thực hiện hai bước riêng: trả `NUM_WORKERS` về 0 và xác nhận code khớp chính xác hash baseline `39106c29a962b173`; sau đó chỉ đổi `INFER_BATCH` từ 16 lên 64. Đối chiếu với source tại commit `5bc4d62` xác nhận H2 chỉ khác đúng batch inference. Không quy chênh lệch giữa H1 và H2 hoàn toàn cho batch, vì hai cấu hình đó còn khác số worker.

Các lệnh đã chạy:

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -u run.py s1 bench --tag infer64
.\.venv\Scripts\python.exe run.py s1 report
```

Không chạy thêm profile train cho H2: thay đổi nằm ở inference loader, còn cấu hình train giữ nguyên. Không trình bày profile baseline hoặc H1 thành profile của `infer64`.

| Chỉ số | Baseline | H2, `infer64` |
|---|---:|---:|
| Batch inference / số worker | 16 / 0 | 64 / 0 |
| Thời gian train | 17,220343 s | 15,892307 s |
| Throughput train | 580,708519 ảnh/s | 629,235273 ảnh/s |
| Loss trung bình 20% bước cuối | 1,825462 | 1,922611 |
| Throughput inference | 1.648,286894 ảnh/s | 2.878,443338 ảnh/s |
| p50 theo batch inference | 4,138700 ms | 8,506150 ms |
| p95 theo batch inference | 6,764590 ms | 8,736100 ms |
| Cold start trong phạm vi benchmark | 0,187098 s | 0,160310 s |
| Agreement với tham chiếu FP32 | 100% | 99,95% |

Từ giá trị đầy đủ trong JSON: speed-up inference **1,746324×**, throughput tăng **74,63%**; p95 của cả batch tăng **29,14%**. Đây là đánh đổi giữa throughput và latency theo batch, chưa phải p95 của request dịch vụ bao gồm chờ gom batch và các tầng khác.

`valid: true`, `agreement_ok: true`. Agreement chính xác là `0.9995`, tương ứng 1.999/2.000 dự đoán khớp tham chiếu; vẫn đạt guard 98%. CLI làm tròn ba chữ số nên in `1.000`; không ghi nhận thành giá trị chính xác 100%. Chưa phân tích riêng dự đoán không khớp nên không khẳng định nguyên nhân của sai khác đó.

Loss phần cuối tăng **5,32%**, vẫn đạt guard `1.15 × baseline.loss_tail_mean`. Train đủ 625 bước trên 10.000 ảnh, inference đủ 2.000 ảnh. Throughput train đo lại là **1,083565×** baseline, nhưng code/batch train và optimizer không đổi; không quy khác biệt thời gian hoặc loss train cho việc tăng batch inference.

**Diễn giải:** H2 cải thiện throughput inference trong lượt đo này, đồng thời làm latency theo batch tăng. Kết quả phù hợp với giả thuyết batching, nhưng chưa có phép đo riêng mức sử dụng GPU hoặc peak VRAM để xác nhận cơ chế và mức dùng bộ nhớ.

**Quyết định hiện tại:** `infer64` có throughput inference cao nhất trong ba tag đã đo; đây là ứng viên hiện tại, chưa phải lựa chọn cuối cho mọi SLO. Chưa bắt đầu H3 hoặc export `results/s1.json`.

## 10. Các yêu cầu CP2 còn lại

- Đã có hai lượt thử hợp lệ ngoài baseline là `workers2` và `infer64`; cần ít nhất một lượt hợp lệ tiếp theo để đạt yêu cầu tối thiểu ba lượt. Mỗi lượt thay một yếu tố so với đối chứng đã nêu và giữ tag/commit tương ứng.
- Đã có bằng chứng một thay đổi không giúp ích là H1. Học viên cần kiểm chứng và tự diễn đạt phần giải thích khi hoàn thiện bài nộp.
- So sánh, tự giải thích các lượt đo, chọn tag phù hợp rồi export `results/s1.json`.
- Giữ nguyên raw JSON, baseline, timestamp, hash và code tương ứng từng tag; không ghi đè baseline để thay kết quả cũ.
