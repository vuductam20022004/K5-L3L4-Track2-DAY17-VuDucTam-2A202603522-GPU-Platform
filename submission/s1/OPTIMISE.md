# S1 — Baseline và kết quả thử nghiệm H1–H5

> Vũ Đức Tâm — MSSV 2A202603522.

## 1. Phạm vi hiện tại và bằng chứng

Hiện có sáu tag: **`baseline`**, **`workers2`**, **`infer64`**, **`amp_fp16`**, **`gpu_preprocess`** và **`loss_sync`**. Đã có năm lượt thử hợp lệ ngoài baseline, gồm cả thay đổi không giúp ích. Chọn `loss_sync` và export [results/s1.json](../../results/s1.json). Tự kiểm riêng script S1 đạt **25/25 điểm ước tính**; ngưỡng GPU còn tạm thời và phần TA chưa chấm. Mục 12 giữ lại mốc 22/25 sau H3; kết quả cuối ở mục 16–17.

- [Benchmark baseline](../../results/s1/bench_baseline.json): cấu hình, train, inference và guard tính đúng.
- [Profile baseline summary](../../results/s1/profile_baseline_summary.json): median thời gian chờ dữ liệu và nhóm truyền/tính toán.
- [Benchmark workers2](../../results/s1/bench_workers2.json): kết quả train/inference của H1.
- [Profile workers2 summary](../../results/s1/profile_workers2_summary.json): kiểm tra thay đổi thời gian chờ dữ liệu.
- [Benchmark infer64](../../results/s1/bench_infer64.json): kết quả H2 với batch inference 64 và worker 0.
- [Benchmark amp_fp16](../../results/s1/bench_amp_fp16.json): kết quả H3 bật AMP FP16 trên cấu hình H2.
- [Benchmark gpu_preprocess](../../results/s1/bench_gpu_preprocess.json), [profile H4](../../results/s1/profile_gpu_preprocess_summary.json) và [kiểm chứng preprocessing](../../results/s1/preprocess_validation.json).
- [Benchmark loss_sync](../../results/s1/bench_loss_sync.json): kết quả H5, cấu hình được chọn cuối CP2.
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

Cấu hình baseline được giữ trong commit `5bc4d62`; H1 tại `29779ae`, H2 tại `5383d9b`. H3 bật AMP FP16 có hash `b82b7cc9a60d7559`, lưu ở commit `a1b6b1a`; H4 hash `6f83fc8b9b1aef1e`, lưu ở commit `46e95fb`. Sau H3 đã phục hồi H2 trước khi thử H4, rồi dùng H4 làm đối chứng H5. Code cuối CP2 là H5: worker 0, batch train 16, batch inference 64, FP32, preprocessing GPU, gom đọc loss, hash `e223d506beebe6f9`, khớp tag được export. H5 và bản tổng hợp cuối đã được học viên đọc duyệt; các bằng chứng trước đó giữ nguyên.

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

**Quyết định tại mốc H2:** `infer64` có throughput inference cao nhất trong ba tag lúc đó; đã lưu code và kết quả trong commit `5383d9b` trước khi bắt đầu H3. Vẫn cần cân nhắc SLO khi chọn cấu hình cuối.

## 10. H3 — Kế hoạch AMP FP16 trước khi sửa

Đối chứng trực tiếp của H3 là H2, đã lưu trong commit `5383d9b`, hash pipeline `604becfe4ad73937`.

**Giả thuyết:** AMP FP16 có thể giảm chi phí tính toán GPU trong train và inference. Dùng autocast cho forward/loss và GradScaler khi train, giữ trọng số model ở FP32; không ép toàn model sang half. Backward đặt ngoài autocast theo [hướng dẫn PyTorch 2.6](https://docs.pytorch.org/docs/2.6/amp.html). Đây là một thay đổi về chế độ precision, không ghép thêm tối ưu dữ liệu/layout.

| Nội dung | Kế hoạch H3 |
|---|---|
| Một yếu tố thay đổi so với H2 | FP32 → AMP FP16 trên CUDA, điều khiển bởi `AMP_ENABLED` |
| Giữ nguyên | Worker 0, batch train 16, batch inference 64, model, optimizer/LR, dữ liệu, preprocessing, layout và harness |
| Tag | `amp_fp16` |
| Guard | GPU hợp lệ, agreement ≥98%, loss phần cuối không vượt guard so với baseline |
| Đánh đổi cần đo | Throughput, p95 theo batch, cold start và sai khác dự đoán/loss |
| Trạng thái khi ghi kế hoạch | Chưa sửa code AMP hoặc chạy tag này |

So sánh H3/H2 để xem tác động precision; speed-up H3/baseline là kết quả kết hợp batch inference của H2 với AMP của H3. Không chạy profiler frozen để khẳng định hiệu quả AMP: vòng train của profiler là FP32 tham chiếu và không gọi `train_one_epoch` đã sửa. Hiệu quả H3 phải lấy từ benchmark.

## 11. Kết quả H3 — `amp_fp16`

Chỉ đổi chế độ precision trên cấu hình H2: `AMP_ENABLED = True`, autocast FP16 cho forward/loss và inference, GradScaler khi train. Không thay batch, worker, optimizer, dữ liệu, preprocessing hoặc layout. Trọng số model giữ FP32 và checkpoint được benchmark lưu theo contract. Codex thực hiện theo yêu cầu học viên; phần tổng hợp và diễn giải dưới đây có AI hỗ trợ, chờ học viên kiểm chứng.

Đã chạy `s1 bench --tag amp_fp16` và `s1 report`. Không chạy profile frozen để khẳng định AMP, vì vòng train của profiler vẫn là FP32 tham chiếu.

| Chỉ số | Đối chứng H2 | H3, `amp_fp16` |
|---|---:|---:|
| Thời gian train | 15,892307 s | 15,982074 s |
| Throughput train | 629,235273 ảnh/s | 625,701035 ảnh/s |
| Loss trung bình phần cuối | 1,922611 | 1,855491 |
| Throughput inference | 2.878,443338 ảnh/s | 2.480,384807 ảnh/s |
| p50 theo batch inference | 8,506150 ms | 6,409800 ms |
| p95 theo batch inference | 8,736100 ms | 14,769340 ms |
| Cold start trong phạm vi benchmark | 0,160310 s | 0,179664 s |
| Agreement với tham chiếu FP32 | 99,95% | 99,95% |

H3 hợp lệ trên GPU, agreement `0.9995` đạt guard 98%, loss phần cuối tăng khoảng **1,64% so với baseline** và đạt guard 15%. Có đủ 10.000 ảnh train, 2.000 ảnh test.

So với H2, throughput train là **0,994383×**, inference là **0,861710×**. So với baseline, lần lượt là **1,077479×** và **1,504826×**; tỷ lệ inference so với baseline bao gồm cả batch 64 của H2, không phải hiệu quả riêng của AMP.

**Diễn giải:** AMP làm p50 theo batch thấp hơn trong lượt này nhưng p95 cao hơn và throughput inference thấp hơn H2. Train gần tương đương H2; một lượt đo chưa đủ để diễn giải chênh lệch nhỏ này như hiệu quả ổn định. Chưa đo tách từng loại chi phí của autocast, GradScaler hoặc mức sử dụng GPU; không kết luận FP16 luôn nhanh hơn hoặc luôn chậm hơn.

**Quyết định:** không chọn H3 thay H2 cho tải đang đo. Code và raw kết quả H3 được giữ trong commit local `a1b6b1a`; chọn lại H2 vì có throughput inference cao hơn, p95 và cold start cũng thấp hơn H3. Đã phục hồi đúng code H2 và export từ tag `infer64`.

## 12. Mốc CP2 sau H3 — trước khi tối ưu bổ sung

- Đã có ba lượt thử hợp lệ ngoài baseline: `workers2`, `infer64`, `amp_fp16`. Mỗi lượt giữ đối chứng được nêu ở kế hoạch và có raw kết quả tương ứng.
- Đã có bằng chứng một thay đổi không giúp ích là H1. Học viên cần kiểm chứng và tự diễn đạt phần giải thích khi hoàn thiện bài nộp.
- Đã so sánh các lượt, chọn `infer64`, phục hồi đúng code và export `results/s1.json` bằng CLI của lab.
- Giữ nguyên raw JSON, baseline, timestamp, hash và code tương ứng từng tag; không ghi đè baseline để thay kết quả cũ.

Lệnh export đã chạy:

```powershell
.\.venv\Scripts\python.exe run.py s1 export --tag infer64
```

Đầu vào được chuyển cho S2/S3 trong [s1.json](../../results/s1.json): `source: bench_infer64.json`, `valid: true`, `X_gpu_img_s: 2878.4433379458314`, `batch: 64`, `p95_ms: 8.7361000594683`, `T_cold_s: 0.16031030006706715`.

Đã chạy riêng phần tự kiểm S1 `_s1` trong [grader/evaluate.py](../../grader/evaluate.py), không chạy các bài S2/S3 chưa làm. Kết quả script ước tính **22/25**: baseline 3/3; ba lượt hợp lệ 6/6; inference speed-up 7/8; train speed-up và loss 2/4; timing 2/2; export 2/2.

Giới hạn còn lại về hiệu năng: best inference **1,746324×** chưa đạt mục tiêu tạm **2,0×** của lớp GPU này; best train **1,083565×** chưa đạt mục tiêu tạm **1,2×**. [Ngưỡng GPU](../../grader/thresholds.py) đang có `GPU_THRESHOLDS_CALIBRATED = False`, nên đây không phải điểm S1 chính thức đã hiệu chuẩn. Phần TA 10 điểm và vấn đáp chưa được chấm; đủ lượt đo/sản phẩm không đồng nghĩa đạt điểm tối đa.

Phần thực nghiệm và export CP2 đã hoàn tất ở cấu hình được chọn. Bản tổng hợp, commit H3 local và thay đổi chọn/export còn chờ học viên đọc duyệt trước khi push; các nhận xét cá nhân cần học viên kiểm chứng và hoàn thiện theo `RULES.md`.

## 13. H4 — Kế hoạch cải thiện thêm hiệu năng trước khi sửa

Sau mức tự kiểm 22/25, tiếp tục thử một thành phần còn tốn chi phí theo profile: đường tiền xử lý ảnh. Đối chứng là H2 FP32, hash `604becfe4ad73937`, không dùng AMP của H3.

**Giả thuyết:** DataLoader trả ảnh `uint8` gốc; chuyển ảnh lên thiết bị rồi resize/normalize theo batch có thể giảm công việc PIL theo từng ảnh trên CPU và giảm lượng dữ liệu truyền CPU–GPU. Giữ nguyên ý nghĩa resize bilinear và normalize bằng cách kiểm chứng trực tiếp với PIL/torchvision độc lập trước benchmark. Đây là thay đổi vị trí/cách thực thi tiền xử lý, không thay model, tập ảnh, nhãn hoặc phép chấm.

| Nội dung | Kế hoạch H4 |
|---|---|
| Một thành phần thay đổi so với H2 | Tiền xử lý ảnh từ CPU theo từng ảnh sang thiết bị theo batch, đầu vào loader giữ `uint8` |
| Giữ nguyên | Worker 0, batch train 16, batch inference 64, FP32, model/optimizer, kích thước 64×64, MEAN/STD, dữ liệu và harness |
| Tương thích đo | Preprocessing gắn vào model bằng forward pre-hook, không thêm tham số/buffer vào state dict; benchmark/reference vẫn độc lập |
| Kiểm tra trước benchmark | So ảnh sau resize và tensor normalize với PIL/torchvision; kiểm tra state-dict keys và forward |
| Tag dự kiến | `gpu_preprocess` |
| Guard bắt buộc | Agreement ≥98%, loss không vượt guard, đủ ảnh và GPU hợp lệ |
| Trạng thái khi ghi kế hoạch | Chưa sửa pipeline hoặc chạy benchmark H4 |

Resize dự kiến thực hiện hai chiều với lượng tử hóa 8-bit sau mỗi chiều để giữ semantics của PIL cho ảnh RGB đang dùng; cần kiểm chứng, không mặc định mọi cách resize GPU đều cho cùng kết quả. Tham khảo [Pillow 11.1 Resample.c](https://github.com/python-pillow/Pillow/blob/11.1.0/src/libImaging/Resample.c) và [PyTorch interpolate](https://docs.pytorch.org/docs/2.6/generated/torch.nn.functional.interpolate.html).

## 14. Kết quả H4 — `gpu_preprocess`

Codex thực hiện thay đổi và chạy phép đo trên GPU local theo yêu cầu học viên. Đây là bản tổng hợp có AI hỗ trợ để học viên đọc, kiểm chứng và diễn đạt được khi vấn đáp.

Loader trả ảnh gốc `uint8`; model pre-hook resize bilinear hai chiều, làm tròn 8-bit sau mỗi chiều rồi normalize trên thiết bị. Không thay batch, precision, model hoặc optimizer so với H2. Hash pipeline: `6f83fc8b9b1aef1e`.

Kiểm chứng độc lập bằng [check_preprocess.py](check_preprocess.py) với PIL/torchvision trên toàn bộ 12.000 ảnh: **147.456.000 giá trị pixel đều khớp chính xác**, sai số tensor normalize lớn nhất `4.76837158203125e-7`. State-dict keys khớp ResNet tham chiếu; forward qua hook khớp forward với preprocessing gọi tường minh. Sai số logits với tensor normalize độc lập được lưu như chẩn đoán, không dùng nó thay guard dự đoán của benchmark. Kết quả ở [preprocess_validation.json](../../results/s1/preprocess_validation.json); đây là kiểm tra tính đúng, không phải benchmark tốc độ. Trong quá trình viết kiểm tra, ngưỡng logits `1e-5` trên model ngẫu nhiên quá chặt đã được thay bằng kiểm tra pixel/tensor đầu vào và hook; guard FP32 của lab vẫn nguyên vẹn.

| Chỉ số | Đối chứng H2 | H4 |
|---|---:|---:|
| Throughput train | 629,235273 ảnh/s | 672,298751 ảnh/s |
| Thời gian train | 15,892307 s | 14,874340 s |
| Loss trung bình phần cuối | 1,922611 | 1,890892 |
| Throughput inference | 2.878,443338 ảnh/s | 4.134,937909 ảnh/s |
| p50 theo batch inference | 8,506150 ms | 9,128800 ms |
| p95 theo batch inference | 8,736100 ms | 21,295360 ms |
| Cold start | 0,160310 s | 0,148542 s |
| Agreement với FP32 | 99,95% | 100% |

Bằng chứng: [bench_gpu_preprocess.json](../../results/s1/bench_gpu_preprocess.json). H4 hợp lệ, đủ 10.000 ảnh train/2.000 ảnh test; loss cao hơn baseline **3,58%**, đạt guard 15%. So H2, train **1,068438×**, inference **1,436519×**. So baseline, train **1,157722×**, inference **2,508628×**. Inference đã vượt mục tiêu tạm 2×; train còn thiếu khoảng 3,65% để đạt 696,850223 ảnh/s, tương ứng 1,2× baseline.

Profile H4 ghi nhận median chờ dữ liệu **1,208800 ms** và nhóm chuyển/tính toán **39,959700 ms**, so với baseline 17,232800/42,110300 ms. [profile_gpu_preprocess_summary.json](../../results/s1/profile_gpu_preprocess_summary.json) phản ánh đường dữ liệu mới vì pre-hook được gọi cả trong vòng profile. Không cộng hoặc chia các median này để thay số đo throughput toàn epoch.

**Giới hạn so sánh latency:** H4 đưa preprocessing vào model pre-hook nên thời gian `infer_step` gồm cả preprocessing GPU; baseline/H2 làm preprocessing CPU trước bộ đếm latency này. Throughput toàn lượt đều bao gồm chuẩn bị dữ liệu nên vẫn so sánh được, nhưng không quy chênh lệch p95 thành chênh lệch riêng model hoặc p95 request dịch vụ. Chọn H4 làm đối chứng cho thử nghiệm tiếp theo vì throughput đã cải thiện và vẫn qua kiểm tra đúng.

## 15. H5 — Kế hoạch giảm đồng bộ loss trước khi sửa

Đối chứng H4: hash pipeline `6f83fc8b9b1aef1e`. Vòng train hiện gọi `loss.item()` ở cả 625 bước. Theo [PyTorch Performance Tuning Guide](https://docs.pytorch.org/tutorials/recipes/recipes/tuning_guide.html#avoid-unnecessary-cpu-gpu-synchronization), đọc scalar CUDA về CPU gây đồng bộ; đó là giả thuyết chi phí cần thử, chưa có phép đo tách riêng chi phí của mỗi lần gọi.

**Một yếu tố thay đổi:** giữ loss đã `detach()` trên thiết bị, chỉ đọc scalar khi in log mỗi 100 bước và chuyển cả danh sách về CPU cuối epoch. Giữ nguyên mỗi loss trả về, đủ 625 giá trị `float`; toàn bộ chuyển cuối vẫn nằm trong thời gian train benchmark. Không giữ computation graph, không bớt bước train hoặc chuyển công việc ra ngoài vùng đo.

- Tag dự kiến: `loss_sync`.
- Giữ nguyên H4: worker 0, batch train 16/inference 64, FP32, preprocessing, model, optimizer/LR, dữ liệu và harness.
- Kỳ vọng: train tăng nhờ giảm các điểm đồng bộ khi ghi loss; inference không đổi về code, số đo vẫn có dao động.
- Guard: GPU hợp lệ, đủ ảnh/bước, agreement ≥98%, loss phần cuối ≤1,15× baseline. Kiểm tra contract list loss và đo lại bằng CLI.
- Không dùng profiler frozen để khẳng định hiệu quả H5 vì vòng đó không gọi `train_one_epoch` đã sửa.
- Trạng thái khi ghi kế hoạch: chưa sửa vòng ghi loss hoặc chạy tag H5.

## 16. Kết quả H5 — `loss_sync`

Chỉ đổi cách lấy scalar loss so với H4: giữ tensor `detach()`, đọc trung bình khi in log mỗi 100 bước, cuối epoch gom về CPU và trả đủ danh sách loss. Không giữ graph, không thay forward/backward, optimizer, precision, dữ liệu hoặc batch. Chuyển loss cuối epoch vẫn nằm trong vùng đo train. Hash pipeline `e223d506beebe6f9`.

| Chỉ số | Đối chứng H4 | H5 |
|---|---:|---:|
| Thời gian train | 14,874340 s | 13,418689 s |
| Throughput train | 672,298751 ảnh/s | 745,229301 ảnh/s |
| Loss trung bình phần cuối | 1,890892 | 1,870712 |
| Throughput inference | 4.134,937909 ảnh/s | 5.213,870355 ảnh/s |
| p50 theo batch inference | 9,128800 ms | 9,140350 ms |
| p95 theo batch inference | 21,295360 ms | 9,366645 ms |
| Cold start | 0,148542 s | 0,173044 s |
| Agreement với FP32 | 100% | 100% |

[bench_loss_sync.json](../../results/s1/bench_loss_sync.json) xác nhận GPU hợp lệ, **10.000 ảnh train/625 bước/625 loss**, inference 2.000 ảnh; agreement chính xác `1.0`. Loss phần cuối cao hơn baseline **2,48%**, dưới guard 15%.

Train H5/H4 đạt **1,108479×**, phù hợp giả thuyết giảm đồng bộ khi ghi loss. Chỉ có một lượt đo cho mỗi cấu hình và chưa tách riêng chi phí từng lần đồng bộ, nên chưa khẳng định mức tăng này ổn định. Inference không đổi về code so với H4; số đo cao hơn **1,260931×** và p95 giảm trong lượt H5 không được quy cho việc đổi log loss của train. Cần lặp đo có kiểm soát nếu muốn khẳng định tác động nhân quả hoặc độ ổn định; ở đây giữ nguyên cả hai raw kết quả.

So baseline, H5 đạt train **1,283310×**, inference **3,163206×**, vượt cả mục tiêu tạm 1,2× và 2×. Không tạo profile H5 để gán hiệu quả cho `train_one_epoch`, vì profiler frozen dùng vòng train riêng.

## 17. Chốt CP2 sau H5

Chọn H5 `loss_sync`: qua guard, có throughput train và inference cao nhất trong sáu tag đã đo, batch inference 64. Giữ FP32; không chọn AMP hoặc worker 2. Đây là lựa chọn theo throughput cho bài lab; p95 theo batch 9,366645 ms vẫn cao hơn baseline 6,764590 ms và phạm vi timing preprocessing thay đổi như mục 14, nên không khẳng định đạt SLO request thực tế.

Đã chạy:

```powershell
.\.venv\Scripts\python.exe run.py s1 report
.\.venv\Scripts\python.exe run.py s1 export --tag loss_sync
```

Export cuối [s1.json](../../results/s1.json): `source: bench_loss_sync.json`, `valid: true`, `X_gpu_img_s: 5213.870355030262`, `batch: 64`, `p50_ms: 9.140349982772022`, `p95_ms: 9.366644953843206`, `T_cold_s: 0.17304379993584007`.

Tự kiểm chỉ phần `_s1` của [grader/evaluate.py](../../grader/evaluate.py) đạt **25/25 điểm script ước tính**:

| Mục script S1 | Điểm |
|---|---:|
| Baseline hợp lệ trên GPU | 3/3 |
| Ít nhất ba lượt tối ưu hợp lệ, đạt guard dự đoán | 6/6 |
| Inference speed-up | 8/8 |
| Train speed-up và loss guard | 4/4 |
| Timing nhất quán | 2/2 |
| Export từ lượt đo thật | 2/2 |

Kiểm tra FROZEN trả danh sách rỗng; code hiện tại khớp hash H5. Các raw kết quả trước được giữ nguyên; không sửa ngưỡng hoặc hạ tầng chấm. Không chạy `grade` tổng vì S2/S3 chưa thực hiện. `GPU_THRESHOLDS_CALIBRATED = False` vẫn áp dụng: 25/25 là tự kiểm script công khai, không phải điểm chính thức; TA 10 điểm và vấn đáp chưa chấm.

CP2 đã có đủ baseline/profile, năm lượt thử, thay đổi không giúp ích, STACK, OPTIMISE, báo cáo và export. Học viên đã đọc duyệt và yêu cầu commit/push. Mốc chốt H5 là **`S1: loss_sync`**, cùng lịch sử H3/H4 đã lưu trước đó.
