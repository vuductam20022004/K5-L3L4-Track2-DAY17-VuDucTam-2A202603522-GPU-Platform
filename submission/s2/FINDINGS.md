# S2 — Kết quả CP3–CP4: matrix, shard và autoscaling

Vũ Đức Tâm — MSSV 2A202603522. Số đo được chạy thật bằng CLI trên máy local, không sửa tay JSON. CP4 gồm shard chạy bằng process thật và autoscaling ; không nhận mô phỏng là số đo cụm production.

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

Tại mốc commit CP3, CP4 chưa thực hiện. Phần CP4 đã được triển khai sau đó; kế hoạch trước sửa và kết quả nằm ở mục 7–10 dưới đây.

## 6. Nguồn tham khảo

- [Hướng dẫn S2](../../docs/s2-cluster.md), [CHECKPOINTS](../../CHECKPOINTS.md), [RULES](../../RULES.md), [RUBRIC](../../RUBRIC.md).
- [Python 3.12 threading](https://docs.python.org/3.12/library/threading.html): GIL trong CPython và trường hợp IO.
- [Python 3.12 hashlib](https://docs.python.org/3.12/library/hashlib.html): nhả GIL khi constructor/update nhận hơn 2047 byte.
- [Python 3.12 multiprocessing](https://docs.python.org/3.12/library/multiprocessing.html#safe-importing-of-main-module): spawn và bảo vệ main.
- [Python 3.12 ProcessPoolExecutor](https://docs.python.org/3.12/library/concurrent.futures.html#concurrent.futures.ProcessPoolExecutor): yêu cầu pickle và import được main.
- [Python 3.12 asyncio.gather](https://docs.python.org/3.12/library/asyncio-task.html#asyncio.gather), [Semaphore](https://docs.python.org/3.12/library/asyncio-sync.html#asyncio.Semaphore): thứ tự kết quả và giới hạn concurrency.

## 7. CP4 — Kế hoạch trước khi sửa shard/policy

Chẩn đoán trước sửa: `hash(str)` được salt theo process nên các worker spawn có thể bất đồng về nơi nhận một ID; key chỉ chứa depot khiến kho đông dồn vào một worker ngay cả khi hash ổn định. Dự kiến dùng toàn bộ ID làm key và SHA-256 UTF-8 modulo n. Kiểm tra lại bằng runner 6.000 kiện/4 process: mỗi kiện đúng một lần, không mất/trùng, imbalance ≤1,25. Thêm kiểm tra hash với các PYTHONHASHSEED khác nhau và dữ liệu sinh từ các seed khác để tránh chỉ đúng trên bộ mặc định.

Policy dự kiến chỉ dùng quan sát hiện tại/lịch sử, không đọc seed/trace tương lai hoặc reference cost. Tính tốc độ tăng backlog từ hai lần quan sát, dự phóng backlog tới sau cold start, chia lượng việc này cho capacity và khoảng phục hồi `max(DECIDE_EVERY, cold_s)`. Target là worker Ready hiện có cộng số worker cần để xử lý backlog dự phóng; so với tổng Ready + Starting để không yêu cầu lại những worker đã cấp. Starting chỉ được tính là năng lực sắp có, không coi là đang phục vụ ngay. Khi không còn backlog, giữ worker trong cửa sổ `max(2·DECIDE_EVERY, cold_s)`, giữ pending worker tới Ready, rồi giảm từng nấc một nửa, tối thiểu MIN; clamp mọi target trong [MIN, MAX].

Giả thuyết: queue policy phản ứng với nhu cầu IO ngay cả khi CPU thấp; giảm p95 wait và phần phạt, đổi lại có thể tốn nhiều worker-giây hơn CPU policy. So hai policy bằng cùng seed MSSV và `T_cold` thật từ S1. Kiểm tra thêm seed khác và cold 10/40 s theo yêu cầu đánh giá; các lượt này là mô phỏng replay, không phải benchmark GPU hoặc cụm production. Kế hoạch được ghi trước khi sửa/chạy queue policy; chưa có kết quả để kết luận.

## 8. CP4 — Kết quả sửa shard

`shard_key` trả toàn bộ ID gồm depot/route/sequence. `shard_of` dùng `int.from_bytes(sha256(key.encode("utf-8")).digest(), "big") % n`, từ chối n không dương. Không dùng `hash()` salt theo process và không gom toàn bộ một depot vào một key. Không sửa runner frozen, danh sách kiện hoặc đặt `PYTHONHASHSEED` cố định để che lỗi.

| Chỉ số | Starter | Sau sửa |
|---|---:|---:|
| Tổng ID đầu vào | 6.000 | 6.000 |
| ID xử lý đúng một lần | 2.336 | 6.000 |
| ID bị trùng | 3.102 | 0 |
| ID bị thiếu | 562 | 0 |
| Số kiện worker 0/1/2/3 nhận | 4.255/3.603/341/341 | 1.513/1.485/1.464/1.538 |
| Imbalance | 2,836667× | 1,025333× |

Nguồn: [shard_starter.json](../../results/s2/shard_starter.json), [shard.json](../../results/s2/shard.json). Imbalance là `max(counts)/(6000/4)`, đạt ngưỡng ≤1,25. Wall time sau sửa 2,635584 s; không coi đây là bằng chứng tăng tốc vì starter làm sai và số lượt xử lý khác.

Kiểm tra bổ sung trong [check_cp4.py](check_cp4.py): cùng assignment dưới ba `PYTHONHASHSEED` (1, 97, random), ID khác nhau trong cùng depot không bị rút gọn thành một key; ba bộ dữ liệu seed 1/17/101 và n=1/2/4/8 đều ở trong khoảng rank và đạt imbalance ≤1,25. Runner process thật xác nhận đúng-một-lần trên bộ mặc định. Hash modulo n bảo đảm mapping ổn định khi n cố định; khi đổi n nhiều ID có thể chuyển worker, không coi đây là consistent hashing hoặc cơ chế chống trùng khi retry hệ phân tán.

## 9. CP4 — Policy queue và so sánh A/B

### Cách tính target

Giữ nguyên toàn bộ `policy_cpu`, Obs, MIN/MAX, chu kỳ quyết định 5 s và harness. Chỉ cài `policy_queue` theo kế hoạch mục 7:

```text
current = ready + starting
growth = max(0, (waiting - previous_waiting) / elapsed_seconds)
horizon = max(DECIDE_EVERY, cold_s)
projected_queue = waiting + growth · max(0, cold_s)
extra = ceil(projected_queue / (capacity · horizon))
desired = max(current, ready + extra)       khi waiting > 0
```

`growth` là tốc độ tăng ròng backlog, không phải số request đến mỗi giây. Vì vậy phép dự phóng không phải dự báo tải chính xác. So target tuyệt đối `ready + extra` với `current` tránh cộng lại toàn bộ extra vào cả worker đang Starting. Starting chưa xử lý việc hiện tại; chỉ dự kiến giúp giảm backlog sau cold start. Policy không đọc seed, trace, reference cost hoặc thời điểm burst trong tương lai; không dùng CPU thấp làm tín hiệu queue đã rỗng.

Khi backlog rỗng, giữ pending worker; chờ `max(2·DECIDE_EVERY, cold_s)` kể từ áp lực queue hoặc lần giảm gần nhất rồi giảm về `ceil(current/2)`. Clamp về [1,16]. Đây là chọn lựa giữa chi phí giữ worker và trả cold start khi phải bật lại. Chỉ một policy được cài và kiểm tra trong CP4, không tìm tham số theo từng public seed. Policy chưa cam kết xử lý tốt mọi kiểu tải hoặc cold start.

### A/B với seed MSSV và cold start S1

Hai lệnh CLI dùng cùng **seed 1391**, `cold_s = 0.17304379993584007` từ [s1.json](../../results/s1.json), `capacity = 8 tasks/s/worker` mặc định của simulator, 90 s sinh tải. Capacity 8 là thông số mô phỏng của lab, không phải throughput GPU 5.213,87 ảnh/s đã đo ở S1.

| Chỉ số | A — CPU | B — Queue |
|---|---:|---:|
| Tổng task đã phục vụ | 1.546 | 1.546 |
| p95 wait | 113 s | 3 s |
| Tỷ lệ task chờ >2 s | 93,5964% | 10,8668% |
| Worker-seconds | 196 | 325 |
| Late task-seconds ngoài SLO | 84.182 | 171 |
| Cost mô phỏng | 17.032,4 | 359,2 |
| Số lần đổi target thực thi | 0 | 10 |
| Thời gian replay kể cả drain | 196 s | 90 s |

Nguồn raw: [autoscale_cpu_sim.json](../../results/s2/autoscale_cpu_sim.json), [autoscale_queue_sim.json](../../results/s2/autoscale_queue_sim.json). Simulator tiếp tục tới khi queue rỗng nên hai khoảng drain khác nhau, nhưng cả hai xử lý đủ cùng 1.546 task. Cost theo lab là **worker-seconds + 0,2 × late task-seconds**, không phải tiền USD: `196 + 0,2×84182 = 17032,4`; `325 + 0,2×171 = 359,2`.

CPU policy giữ một worker. Trong mô phỏng IO, CPU tối đa chỉ 0,15 trong khi target CPU policy là 0,60, nên tín hiệu CPU không phản ánh backlog lên tới 942 task. Queue policy lên tối đa 10 worker, giảm cost **97,89%** và p95 wait **97,35%**, nhưng worker-seconds tăng **65,82%**. Kết quả xác nhận đánh đổi dự kiến; không kết luận queue luôn ít tốn tài nguyên hơn CPU policy.

**SLO chưa đạt hoàn toàn:** p95 queue 3 s vẫn lớn hơn SLO wait 2 s và 10,87% task vi phạm. Chu kỳ quyết định 5 s và cold start có thể khiến phản ứng trễ; chưa tách riêng tác động của từng yếu tố. Simulator có bước 1 s, nên cold S1 0,173 s được đưa vào lịch Ready theo các mốc nguyên giây, không phải mô phỏng chính xác độ trễ dưới 1 s. Đây là số đo mô phỏng, không phải latency request end-to-end hoặc chứng minh đạt SLO production. Chưa chạy `--live` vì đây là tùy chọn, không thay kết quả replay bắt buộc.

### Kiểm tra nhiều seed và cold start

[cp4_validation.json](../../results/s2/cp4_validation.json) do `python -m submission.s2.check_cp4` sinh từ mã kiểm tra và replay frozen. **9 kiểm tra tính đúng đạt**, gồm cả scale-up với CPU=0 nhưng có queue, không xin trùng pending worker, giữ pending qua cold start, cooldown/giảm dần và clamp target. **12 cặp replay** gồm seed 11/12/13 (public) và 101/202/303 (ngoài bộ public), mỗi seed cold 10/40 s: cả hai policy đều drain đủ cùng số task; queue cost thấp hơn CPU, công thức cost đúng và target nằm [1,16]. Các seed bổ sung không phải seed ẩn của TA, chưa chứng minh khả năng tổng quát tuyệt đối.

| Public seed/cold | Cost Queue | Cost tham chiếu công khai | Tỷ lệ Queue/tham chiếu |
|---|---:|---:|---:|
| 11 / 10 s | 800,0 | 886,6 | 0,902323× |
| 11 / 40 s | 9.094,8 | 9.108,2 | 0,998529× |
| 12 / 10 s | 773,2 | 1.223,6 | 0,631906× |
| 12 / 40 s | 9.725,6 | 9.578,2 | 1,015389× |
| 13 / 10 s | 448,0 | 776,8 | 0,576725× |
| 13 / 40 s | 6.413,4 | 6.558,6 | 0,977861× |

Cả sáu tỷ lệ ≤1,25 và cost Queue thấp hơn CPU, đạt guard public của grader. Reference cost chỉ dùng đối chiếu sau triển khai, không được policy đọc. Với cold 40 s, p95 wait ở các public seed vẫn 31–33 s; giữ bằng chứng này để nêu giới hạn cold start dài. Không sửa trace, penalty, ngưỡng hoặc policy CPU để làm đẹp kết quả.

## 10. Chốt CP4 và export S2

Các lệnh đã chạy tại root:

```powershell
.\.venv\Scripts\python.exe run.py s2 shard
.\.venv\Scripts\python.exe run.py s2 autoscale --policy cpu
.\.venv\Scripts\python.exe run.py s2 autoscale --policy queue
.\.venv\Scripts\python.exe -m submission.s2.check_cp4
.\.venv\Scripts\python.exe run.py s2 export
.\.venv\Scripts\python.exe -m submission.s2.selfcheck
```

[s2.json](../../results/s2.json) được CLI export, chứa đủ matrix, scale_w1_processes, shard, autoscale_cpu_sim và autoscale_queue_sim; timeline giữ trong raw hai policy. Không dùng fixture, không sửa JSON raw, không sửa dự đoán CP3 hoặc code S1. Code policy/shard được checksum chuẩn hóa LF trong validation để đối chiếu khi clone Windows/Linux.

Tự kiểm riêng grader S1/S2 từ file có main guard cho kết quả **S1 25/25, S2 30/30 điểm script công khai ước tính**, FROZEN nguyên vẹn. Bằng chứng ở [public_selfcheck.json](../../results/s2/public_selfcheck.json), lệnh tái lập [selfcheck.py](selfcheck.py). Lượt gọi tự kiểm đầu qua stdin bị lỗi Windows spawn không import được `<stdin>`; đã dừng process đó và chạy lại bằng module có main guard, không sửa file frozen hoặc nhận lượt lỗi là kết quả đạt.

CP3–CP4 đã đủ sản phẩm thực nghiệm S2; học viên đã đọc duyệt và yêu cầu commit/push bản cập nhật code/kết quả/FINDINGS/báo cáo. Mốc chốt CP4 là **`S2: shard and queue autoscaling`**. Điểm S2 chính thức còn seed ẩn, phần TA 10 điểm và vấn đáp; S1 vẫn áp dụng ngưỡng GPU chưa hiệu chuẩn. CP5 chưa thực hiện.

Nguồn bổ sung CP4: [Python 3.12 hash và hash randomization](https://docs.python.org/3.12/reference/datamodel.html#object.__hash__), [hashlib SHA-256](https://docs.python.org/3.12/library/hashlib.html), [Kubernetes HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) cho khái niệm tín hiệu metric và ổn định scale-down. Controller và công thức chi phí thực tế là code lab, không coi policy này là bản cài HPA/KEDA production.
