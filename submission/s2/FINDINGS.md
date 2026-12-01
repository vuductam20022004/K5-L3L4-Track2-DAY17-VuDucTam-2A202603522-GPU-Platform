# S2 — Kết quả CP3: matrix và scaling

Vũ Đức Tâm — MSSV 2A202603522. Số đo được chạy thật bằng CLI trên máy local, không sửa tay JSON.

## 1. Dự đoán trước phép đo và môi trường

- Máy Windows 11, Python 3.12.13 trong `.venv`, 12 logical CPU theo fingerprint; chọn **8 worker**. CP3 dùng CPU/IO, không cần GPU.
- [predictions.yaml](predictions.yaml) được học viên đọc xác nhận và lưu tại commit **`e908488` — `S2: predictions`**, trước matrix. Có AI hỗ trợ tra tài liệu và soạn gợi ý trước phép đo theo yêu cầu học viên; các mức speed-up dự đoán là ước lượng, không phải số từ tài liệu hoặc số đo.
- SHA-256 dự đoán giữ nguyên: `edf8f0e489f9e4d093ab8dd3b425fa33ae201aa56db67c1e42171d8c4bcd68fe`, khớp bản đã commit và tiền tố `predictions_sha` của cả hai matrix.
- Unix time commit dự đoán `1796137032`, trước matrix đầu `1796137064.013672` và matrix sau sửa `1796137125.863449`. Không sửa dự đoán sau khi xem kết quả.
- Mỗi ô W1/W2 có 16 task; W3 có 96 task, server local được yêu cầu chờ 60 ms. Thời gian gồm tạo/dọn pool và điều phối theo harness; mỗi cấu hình chỉ đo một lượt nên chưa có khoảng tin cậy.

## 2. Lỗi starter và sửa code

[matrix_starter.json](../../results/s2/matrix_starter.json) là bản sao nguyên byte của JSON do CLI sinh ở lượt đầu: **8/12 ô** có số đo. Ba ô processes lỗi `AttributeError: Can't get local object 'run_processes.<locals>.<lambda>'`; W3 async lỗi `NotImplementedError`. Sau khi giữ bằng chứng này, chạy lại CLI để tạo matrix cuối ở tên chuẩn.

`demo_spawn.py` ban đầu tạo pool ở top level. Process con dùng `spawn` import module và chạy lại phần tạo pool, gây `BrokenProcessPool`. Đưa lệnh chạy vào `main()` dưới guard `if __name__ == "__main__"`; giữ hàm `square` ở module level và giữ start method `spawn`. Lệnh `s2 spawn` sau sửa in `[0, 1, 4, 9, 16, 25, 36, 49]` và báo chạy sạch.

Trong `run_processes`, bỏ lambda cục bộ: gửi trực tiếp hàm import được bằng `submit(fn, *task)`, dùng context `spawn` tường minh. Gửi đủ task trước rồi lấy `future.result()` theo thứ tự đầu vào; việc lấy theo thứ tự không biến thực thi thành tuần tự. Exception từ worker được truyền về thay vì bỏ qua.

Trong `run_async`, dùng `asyncio.Semaphore(n)` bao quanh mỗi lời gọi `await afn(*task)`; `asyncio.gather` trả kết quả theo thứ tự task đầu vào. Reject `n <= 0` để tránh chờ semaphore vô hạn. W3 dùng coroutine IO của workload; W1/W2 vẫn do harness frozen gọi CPU trực tiếp trong event loop, không tự chuyển sang thread/process.

[check_executors.py](check_executors.py) có **6 kiểm tra đều đạt**: process dưới spawn với task nhiều đối số/thứ tự, đầu vào rỗng, truyền exception; async giữ thứ tự khi hoàn thành đảo thứ tự, giới hạn concurrency bằng 2 trong phép kiểm tra, đầu vào rỗng và từ chối giới hạn không dương. Đây là kiểm tra tính đúng, không phải số đo hiệu năng.

## 3. Dự đoán so với matrix sau sửa

Nguồn: [matrix.json](../../results/s2/matrix.json), **12/12 ô có thời gian**, `n = 8`. Speed-up bằng thời gian sequential của cùng workload chia thời gian mode đó. Thời gian tuần tự W1/W2/W3 lần lượt **2,152000 / 1,529541 / 7,489552 s**.

| Workload | Mode | Dự đoán | Thời gian đo (s) | Speed-up đo | Đo trừ dự đoán |
|---|---|---:|---:|---:|---:|
| W1 Python thuần | threads | 0,95× | 1,857596 | 1,158486× | +0,208486 |
| W1 Python thuần | processes | 3,50× | 0,822245 | 2,617224× | −0,882776 |
| W1 Python thuần | async | 0,98× | 1,865765 | 1,153414× | +0,173414 |
| W2 SHA-256 | threads | 3,50× | 0,265372 | 5,763763× | +2,263763 |
| W2 SHA-256 | processes | 2,50× | 0,641761 | 2,383350× | −0,116650 |
| W2 SHA-256 | async | 0,98× | 1,473981 | 1,037694× | +0,057694 |
| W3 IO | threads | 6,00× | 0,794091 | 9,431604× | +3,431604 |
| W3 IO | processes | 4,00× | 1,083964 | 6,909412× | +2,909412 |
| W3 IO | async | 6,50× | 0,762824 | 9,818196× | +3,318196 |

**W1:** dự đoán processes cao hơn số đo: 3,5× so với 2,62×. Processes vẫn nhanh nhất W1, phù hợp khả năng chạy Python trên các interpreter riêng. Chi phí spawn/pickle/điều phối, số task hữu hạn và tranh chấp CPU là các giả thuyết giải thích khoảng cách, chưa được profile tách riêng. Threads và async đo được khoảng 1,15×, khác dự đoán gần 1×; không coi chênh lệch một lượt này là bằng chứng threads vượt GIL hoặc coroutine CPU chạy song song. Thứ tự đo, trạng thái máy và xung CPU có thể ảnh hưởng nhưng chưa được đo riêng.

**W2:** threads đo được 5,76×, cao hơn dự đoán 3,5×. `hashlib.update` nhận khối 1 MiB, lớn hơn ngưỡng 2047 byte để nhả GIL, nên có cơ sở cho tính toán C song song giữa các thread. Processes đạt 2,38×, gần nhưng dưới dự đoán 2,5×; threads nhanh hơn processes trong lượt này, phù hợp giả thuyết overhead process cao hơn với 16 task. Async 1,04× gần dự đoán 0,98×: nhả GIL trong C không tự sinh thêm thread, và lời gọi hash đồng bộ vẫn chặn event loop hiện tại. Không suy ra mọi thư viện C hoặc mọi kích thước khối đều có cùng hành vi.

**W3:** cả ba mode nhanh hơn dự đoán; async 9,82× và threads 9,43×, processes 6,91×. Số đo phù hợp việc chồng lấp chờ IO, nhưng các tỷ lệ **lớn hơn 8×** cần đọc đúng: mức lý tưởng 8× giả định chi phí mỗi task không đổi giữa các mode, còn đây là tỷ lệ hai wall time đo riêng, có overhead và lập lịch khác nhau. Sequential thực tế 7,489552 s, cao hơn phép tính chỉ gồm thời gian chờ yêu cầu `96 × 0,060 = 5,76 s`; async đo 0,762824 s, cũng cao hơn mốc chờ lý tưởng `5,76 / 8 = 0,72 s`. Chưa đo riêng độ trễ từng request, socket hoặc timer OS nên không khẳng định nguyên nhân cụ thể của phần chênh. Giữ nguyên các số đo này, không cắt speed-up xuống 8× và không hiểu chúng là có hơn 8 coroutine đang thực thi lời gọi IO trong semaphore.

Đây là so sánh định lượng, không chấm dự đoán thành đúng/sai bằng một ngưỡng tùy ý. Không sửa dự đoán để khớp số đo.

## 4. Scaling W1 và fit Amdahl

Lệnh theo yêu cầu CP3:

```powershell
.\.venv\Scripts\python.exe run.py s2 scale --w w1 --mode processes --ns 1,2,4,8
.\.venv\Scripts\python.exe -m submission.s2.fit_amdahl
```

Nguồn raw: [scale_w1_processes.json](../../results/s2/scale_w1_processes.json). Tất cả điểm dùng cùng 16 task W1. Baseline của đường scaling là **một process trong chính phép đo scaling**, `T(1) = 2,6155139000620693 s`; không dùng thời gian sequential của matrix nên `S(8)` khác 2,617224× ở mục 3.

| Số process n | T(n) (s) | S(n) = T(1)/T(n) | Hiệu suất S(n)/n |
|---:|---:|---:|---:|
| 1 | 2,615514 | 1,000000× | 100,00% |
| 2 | 1,497839 | 1,746192× | 87,31% |
| 4 | 1,115426 | 2,344857× | 58,62% |
| 8 | 0,852695 | 3,067351× | 38,34% |

Fit mô hình `S(n) = 1 / (s + (1−s)/n)` bằng bình phương tối thiểu trên thời gian chuẩn hóa:

```text
T(n)/T(1) = 1/n + s·(1−1/n)
s = Σ[(1−1/n)·(T(n)/T(1)−1/n)] / Σ[(1−1/n)²], n > 1
```

Giữ `T(1)` đo được, ràng buộc `0 ≤ s ≤ 1`. Kết quả không cần chạm biên: **`s = 0.21834372677294747`**, khoảng **21,83%**, RMSE thời gian **0,052192 s** trên bốn điểm. [fit_amdahl.py](fit_amdahl.py) sinh [amdahl_w1_fit.json](../../results/s2/amdahl_w1_fit.json), ghi rõ đây là kết quả suy ra từ raw cùng SHA-256 nguồn, không phải lượt benchmark mới. Checksum chuẩn hóa CRLF thành LF theo `.gitattributes` trước khi tính để khớp trên Windows/Linux và bản clone; không sửa file raw hoặc giá trị đo.

`s` ở đây là phần không song song được **hiệu dụng của phép đo**, gộp cả chi phí khởi động, điều phối/truyền task và các giới hạn hệ thống; không chứng minh 21,83% dòng code Python là tuần tự. Thêm process vẫn giảm thời gian ở các điểm đã đo nhưng hiệu suất giảm. Mô hình dự báo giới hạn `1/s ≈ 4,58×` khi n rất lớn, song đây là ngoại suy dưới giả định Amdahl; overhead có thể phụ thuộc n nên không phải mức bảo đảm. Chỉ một lượt đo cho mỗi n, chưa có độ bất định hoặc phép fit nhiều biến tách overhead.

## 5. Bằng chứng và trạng thái CP3/CP4

Các lệnh đã thực hiện:

```powershell
# Sau commit e908488, trước sửa executors:
.\.venv\Scripts\python.exe run.py s2 matrix
# Giữ nguyên JSON đầu thành results/s2/matrix_starter.json.
# Sau sửa demo_spawn và executors:
.\.venv\Scripts\python.exe run.py s2 spawn
.\.venv\Scripts\python.exe -m submission.s2.check_executors
.\.venv\Scripts\python.exe run.py s2 matrix
.\.venv\Scripts\python.exe run.py s2 scale --w w1 --mode processes --ns 1,2,4,8
.\.venv\Scripts\python.exe -m submission.s2.fit_amdahl
```

Thực tế `demo_spawn` được chẩn đoán/sửa trước commit dự đoán; `s2 spawn` đạt trước matrix. Việc sửa executors và đo matrix/scaling diễn ra sau commit dự đoán. Danh sách trên nhóm lệnh theo mục đích, không thay thế bằng chứng timestamp/commit.

CP3 đã đủ dự đoán commit trước matrix, spawn chạy sạch, matrix 12/12, scaling 1/2/4/8, fit Amdahl và bản tổng hợp kết quả. Học viên đã đọc duyệt code/kết quả/báo cáo và yêu cầu commit/push. Mốc chốt kết quả là **`S2: matrix and scaling`**, sau commit dự đoán `e908488`.

**CP4 chưa thực hiện:** chưa sửa/chạy shard, chưa viết/chạy `policy_queue`, chưa đo hai policy và chưa export `results/s2.json`. So sánh policy A/B sẽ bổ sung bằng số đo CP4; không coi FINDINGS này là hoàn chỉnh cho toàn S2 hoặc tự nhận điểm S2 tối đa.

## 6. Nguồn tham khảo

- [Hướng dẫn S2](../../docs/s2-cluster.md), [CHECKPOINTS](../../CHECKPOINTS.md), [RULES](../../RULES.md), [RUBRIC](../../RUBRIC.md).
- [Python 3.12 threading](https://docs.python.org/3.12/library/threading.html): GIL trong CPython và trường hợp IO.
- [Python 3.12 hashlib](https://docs.python.org/3.12/library/hashlib.html): nhả GIL khi constructor/update nhận hơn 2047 byte.
- [Python 3.12 multiprocessing](https://docs.python.org/3.12/library/multiprocessing.html#safe-importing-of-main-module): spawn và bảo vệ main.
- [Python 3.12 ProcessPoolExecutor](https://docs.python.org/3.12/library/concurrent.futures.html#concurrent.futures.ProcessPoolExecutor): yêu cầu pickle và import được main.
- [Python 3.12 asyncio.gather](https://docs.python.org/3.12/library/asyncio-task.html#asyncio.gather), [Semaphore](https://docs.python.org/3.12/library/asyncio-sync.html#asyncio.Semaphore): thứ tự kết quả và giới hạn concurrency.
