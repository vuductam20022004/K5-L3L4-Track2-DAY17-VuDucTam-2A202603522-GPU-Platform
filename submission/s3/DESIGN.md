# LogiX-VN — Từ một camera lên 100 camera phân loại ảnh kiện hàng

Vũ Đức Tâm — MSSV 2A202603522. Học viên đã chọn LogiX-VN. Bản này là thiết kế CP5, chưa triển khai Kubernetes hoặc đo ứng dụng end-to-end. Các số đo S1/S2 được giữ nguyên; các giá trị planning được đánh dấu là giả định.

## 1. Ứng dụng, tải và SLO

Người dùng là nhân viên vận hành 100 camera tại các băng chuyền. Một request gồm **một crop RGB và parcel_id/frame_version**, không phải cả batch hoặc toàn ảnh camera. API kiểm tra kích thước/schema, đưa việc vào broker; GPU gom microbatch và trả nhãn/độ tin cậy; writer upsert kết quả, sau đó hệ thống chia tuyến mới được dùng kết quả đã commit. Một request được tính thành công khi kết quả có thể đọc lại, không chỉ khi được nhận vào queue.

**Giả định tải:** prototype một camera có peak 20 crop/s; 100 camera đồng thời tạo `λ_peak = 100 × 20 = 2.000 request/s`, đúng 100× về số camera và tải khi hành vi không đổi. Một ngày giả định 4 giờ ở 2.000 rps và 20 giờ ở 80 rps:

```text
λ_avg = (4×2000 + 20×80)/24 = 400 rps
peak_to_avg = 2000/400 = 5
requests/day = 400×86400 = 34.560.000
```

Chưa có traffic camera production để xác nhận mức này; đây là kịch bản tính công suất, không phải số người dùng thực tế đã phục vụ. Một parcel có thể sinh nhiều frame nên phải chống trùng theo khóa nghiệp vụ, không lấy số frame làm số parcel duy nhất. Crop chuẩn đầu vào 32×32 RGB như dữ liệu lab, giới hạn payload 4 KiB; các camera độ phân giải khác cần edge crop/resize và kiểm định lại model. Peak payload khoảng `2000×4096 = 8,192 MB/s` trước HTTP/TLS; cần tính thêm overhead mạng và broker.

**SLO giả định:** p95 end-to-end ≤500 ms tại peak, với input hợp lệ; theo dõi riêng tỷ lệ thành công mục tiêu ≥99,9% để không làm đẹp latency bằng cách từ chối tải. Ngân sách tham khảo là API 60 ms, chờ queue/batch 100 ms, inference 120 ms, ghi kết quả 50 ms, mạng 50 ms và dự phòng 120 ms. Đây là phân bổ budget, không phải phép chứng minh cộng các p95 độc lập thành p95 chung. Mean dùng trong Little là đại lượng khác, xem mục 3.

**Giới hạn nghiệp vụ:** model S1 là ResNet-18 train một epoch trên CIFAR-10, chỉ dùng làm proxy hiệu năng cho bài lab. Agreement 100% với FP32 không chứng minh accuracy phân loại kiện thực. Trước khi tự động chia tuyến phải có dữ liệu/nhãn kiện thật, bộ holdout, ngưỡng confidence và đánh giá sai tuyến; khi chưa đạt thì chỉ hiển thị gợi ý hoặc chuyển kiểm tra thủ công.

## 2. Nút thắt và bằng chứng từ máy thực hành

| Bằng chứng | Giá trị thật | Ý nghĩa và giới hạn |
|---|---|---|
| [S1 export](../../results/s1.json), `loss_sync` | X = 5.213,870355 ảnh/s, batch 64; p95 batch 9,366645 ms | Throughput full pass trên RTX 2050 local; không phải rps HTTP hoặc p95 end-to-end |
| S1 cold | 0,17304379993584007 s | Phạm vi bench gồm tạo model/load state/prepare và batch đầu sau khi checkpoint đã đọc về CPU; không gồm cấp node, pull image và fetch artifact từ xa |
| [S2 matrix](../../results/s2/matrix.json) W1 | Processes 2,617224×; threads 1,158486× | Python CPU nặng nên cân nhắc process, không kỳ vọng threads tăng tuyến tính; chưa đo API production |
| S2 matrix W2/W3 | W2 threads 5,763763×; W3 async 9,818196× | Thư viện C nhả GIL và chờ IO có thể hưởng lợi từ concurrency; không lấy speed-up này làm X của pod mới |
| [S2 export](../../results/s2.json), CPU/Queue sim | p95 wait 113 s / 3 s; cost 17.032,4 / 359,2 | CPU thấp không phản ánh backlog IO; queue giảm cost nhưng SLO 2 s của simulator vẫn chưa đạt |
| S2 shard | 6.000/6.000 đúng một lần, imbalance 1,025333× | Khóa full ID + SHA-256 giúp phân tán; không tự bảo đảm exactly-once khi broker retry |

GPU tier thực hiện preprocessing batched và forward. API/writer chủ yếu IO, dùng async với semaphore/connection pool hữu hạn; nếu bổ sung Python CPU-heavy phải benchmark process pool riêng. Không coi `ready + starting` là số worker phục vụ ngay. S2 simulator dùng capacity giả lập 8 task/s/worker, không thay capacity này bằng X GPU và không đưa p95 queue 3 s vào ngân sách 500 ms như thể đã đạt.

Nút thắt production còn có thể là batch nhỏ, broker, DB hoặc uplink. Chưa đo riêng các tầng này nên thiết kế đặt cổng kiểm định thay vì nhận mọi giá trị X là sự thật.

## 3. Sizing, Little và cold-start headroom

[design.yaml](design.yaml) là nguồn các giả định nhất quán. Tất cả request đi qua cả ba tầng (`share = 1`), target utilization `ρ = 0,7`.

**X GPU planning** lấy bằng `0,25 × X_S1 = 1.303,4675887575654 request/s/GPU` để dành khoảng cho serving, batch chưa đầy và điều phối. Hệ số 0,25 là lựa chọn bảo thủ chưa được đo xác nhận, không phải quy đổi bảo đảm giữa benchmark và production. API 400 rps/pod và writer 600 rps/pod cũng là giả định cần load test.

| Tầng | X/pod (rps) | ceil(λ/(Xρ)) | Min warm | Peak vận hành có một pod dự phòng | Mean W (s) | L=λW |
|---|---:|---:|---:|---:|---:|---:|
| ingress-api | 400 | 8 | 2 | 9 | 0,025 | 50 |
| parcel-gpu | 1.303,467589 | 3 | 2 | 4 | 0,100 | 200 |
| result-writer | 600 | 5 | 2 | 6 | 0,020 | 40 |

`replicas_peak` trong YAML là kết quả công thức, còn `operational_replicas_peak` cộng một pod dự phòng. Không tự nâng số công thức để làm nó khớp con số dự phòng. Sau khi mất một pod ở trạng thái peak vận hành, công suất tại ρ tương ứng API `8×280=2240`, GPU `3×912,427312=2737,281936`, writer `5×420=2100 rps`, đều còn ≥2.000 theo giả định X. Ở min warm, một pod còn lại đủ xử lý nền 80 rps; không bảo đảm chịu peak nếu chưa pre-warm.

Mean W cho Little là giả định residence time từng tầng, không lấy p95 thay mean. Bổ sung mean queue/batching 0,025 s và mean mạng 0,080 s: tổng mean đường request `0,025+0,025+0,100+0,020+0,080 = 0,250 s`, tương ứng tổng L≈500 tại λ=2.000. Trong đó queue/batch L≈50. Mô hình này giả định ổn định; khi overload backlog tăng liên tục thì không dùng λW như số in-flight cố định. DB/broker là dịch vụ phụ thuộc phải kiểm thử ít nhất 2.000 op/s và độ bền tương ứng, không nằm ngoài giới hạn chỉ vì ghi là managed.

L=50 của API ở bảng chỉ tính pha admission/validation/enqueue 25 ms, không phải toàn bộ kết nối HTTP còn mở khi chờ kết quả. Nếu API giữ kết nối async tới lúc DB commit, cần mô hình cả khoảng 500 request đang ở các pha chờ: giới hạn 128 kết nối/pod cho 9 pod peak cho 1.152 slot, chưa kể số kết nối idle/TLS. Writer giới hạn 32 IO đồng thời/pod; đây là giới hạn planning cần kiểm thử với DB pool thực, không phải concurrency vô hạn.

**Headroom λ·T_cold:**

| Tầng/phạm vi | T_cold | λ·T_cold tại peak |
|---|---:|---:|
| Model theo phép đo S1 | 0,173044 s | 346,087600 request |
| GPU pod/node path planning | 20 s | 40.000 request |
| API pod planning | 10 s | 20.000 request |
| Writer pod planning | 8 s | 16.000 request |

20 s là ngân sách giả định cho full pod startup khi node đã có sẵn; cấp node mới có thể lâu hơn và phải đo riêng. λ·cold ở trên là lượng đến trong thời gian khởi động, chưa trừ phần worker Ready đang xử lý; đây là envelope, không phải khuyến nghị cho phép khách chờ 20 s. 40.000 crop ×4 KiB khoảng 163,84 MB payload, chưa gồm overhead broker/replication. Queue storage đủ chứa không có nghĩa SLO còn đạt.

Vì cần 500 ms, **pre-warm 120 s trước ca**, nâng floor của HPA lên API/GPU/writer 9/4/6; giữ min 2/2/2 ngoài peak. Không để một cron `scale deployment` tranh chấp với HPA: cơ chế lịch phải patch `HPA.spec.minReplicas`, sau ca mới hạ floor về 2. Chưa đóng gói bộ lập lịch này trong manifest. Quan sát queue age và xác nhận Ready đủ trước khi mở peak. Capacity tối đa GPU 6 pod, quota 7 kể cả surge; khi burst 3× lên 6.000 rps thì `ceil(6000/912,427312)=7` GPU phục vụ vượt trần 6, do đó giảm tốc camera/backpressure, không hứa HPA giải quyết được giới hạn vật lý.

**Kịch bản giả định sai:** nếu X GPU thực chỉ bằng một nửa X planning thì peak sizing thành 5 GPU, cộng dự phòng là 6, vừa chạm max; API giảm nửa X thì cần 15 pod, vượt max 12. Khi đó phải đổi quota/công suất đã kiểm định hoặc giảm tải; không chỉ tăng backlog. Mỗi model/resolution/GPU khác phải benchmark lại trước dùng con số này.

## 4. Kiến trúc và tín hiệu scale

```mermaid
flowchart LR
  C[100 camera / crop + ID] --> G[Gateway / auth / rate limit]
  G --> A[API Deployment / async IO]
  A --> Q[Managed durable queue / deadline + ID]
  Q --> I[GPU Deployment / microbatch FP32]
  I --> R[Result queue]
  R --> W[Writer Deployment / bounded async]
  W --> D[(DB unique idempotency key)]
  D --> S[Chia tuyến sau commit]
  Q --> F[Expired / DLQ / kiểm tra thủ công]
  M[Metrics adapter / arrival RPS + queue age/depth] -.-> A
  M -.-> I
  M -.-> W
  P[Prewarm schedule / patch HPA floors] -.-> M
```

API/GPU/writer là Deployment để tái sử dụng worker warm. Broker và DB managed được giả định có HA/backup; không nhận là đã provision. Job dành cho train/đánh giá offline, không cho request 500 ms. Không chọn scale-to-zero/serverless cold path cho GPU vì SLO chặt và cold start chưa đo toàn phần.

HPA v2 dùng external metrics qua adapter, **không scale GPU bằng CPU**. API/writer dùng arrival rate để tránh quá nhiều IO đang chờ; GPU dùng max khuyến nghị từ arrival rate và queue depth. Target AverageValue lần lượt 280/910/420 rps/pod (GPU 910 làm tròn xuống từ 912,427) và queue GPU 50 item/pod. Queue age 100 ms là tín hiệu alert/admission control riêng, không phải lời bảo đảm của target depth: cùng depth có thể cho thời gian chờ khác nhau khi arrival rate/capacity đổi.

Scale-down GPU giữ khuyến nghị 300 s và giảm tối đa một pod/60 s; mục tiêu tránh bật/tắt model liên tục, chấp nhận tốn thêm giờ GPU. HPA controller thật có chu kỳ quan sát riêng, **không phải bản chạy lại policy_queue mỗi 5 s**. S2 chỉ cung cấp lý do chọn metric/hysteresis; phải thử controller production. Adapter không có metric hoặc pod Pending thì giữ floor warm, cảnh báo và hạn chế đầu vào; không giả sử metric hỏng tương đương queue=0. Broker phải phát metric tổng toàn nhóm, không nhân bản cùng queue depth theo từng pod.

Preprocessing GPU phải khớp kiểm chứng PIL của S1; không resize lại lần hai trên CPU. Batch tối đa 64 nhưng chờ tối đa 20 ms. Tại peak chia đều 4 GPU, λ mỗi GPU khoảng 500 rps, trong 20 ms chỉ khoảng 10 ảnh: thường không đầy batch 64. Vì vậy X batch64 không được dùng trực tiếp và hệ số derating phải được kiểm định bằng batch/tải thực. Giới hạn một batch in-flight mỗi GPU để giảm nguy cơ OOM.

## 5. GPU, VRAM và chia sẻ giữa team

Mốc tham chiếu là **RTX 2050 4 GB local** vì có phép đo thật. Giả định cụm đích có các GPU/node đạt cùng lớp hiệu năng đã được qualify; máy hiện tại chỉ có một GPU, không tuyên bố đã có cụm 4–7 GPU. Cụm đích cần Linux, driver/runtime/device plugin tương thích và phép kiểm định trên đúng image. Chưa xác nhận GPU Operator hay Kubernetes GPU hoạt động trên laptop Windows này.

Chọn **dedicated một GPU nguyên chiếc/pod**, min 2, peak vận hành 4, tối đa phục vụ 6, quota 7 để có một slot rolling-update. Không xin `nvidia.com/gpu: 0.5`. Node label `logix.vn/gpu-class=rtx2050-4gb-qualified` do người vận hành chỉ gắn sau khi kiểm tra; label không biến GPU khác thành cùng hiệu năng.

Không chọn time-slicing vì chưa benchmark contention, và NVIDIA nêu rõ nó không tạo cách ly memory/fault như MIG. Không chọn MPS vì chưa kiểm tương thích/độ trễ đa tenant cho workload này. RTX 2050 không nằm trong danh sách GPU hỗ trợ MIG; compute capability 8.6 không tự chứng minh có MIG. Muốn đổi sang GPU hỗ trợ MIG cần tính lại dung lượng partition và đo lại throughput.

Model ResNet-18 FP32 không có KV cache của LLM. VRAM gồm weights, activation theo batch/resolution, CUDA/cuDNN workspace và allocator; S1 chưa đo peak allocated/reserved memory nên không lấy 4 GB làm phần dư đã được xác nhận. Production gate: đo cả batch 1/10/16/64, nhiều lượt dài và max VRAM; giữ ngân sách headroom, giảm batch hoặc nâng GPU nếu không đạt. Khi image/resolution/model đổi, kiểm lại peak memory và SLO.

Online dùng namespace ResourceQuota 7 GPU như manifest và không bật chia sẻ; team khác dùng namespace/node pool khác để không ăn floor phục vụ. Nếu thêm train offline, dùng Kueue ClusterQueue/ResourceFlavor riêng, giả định nominal quota 1 GPU, borrowingLimit 0 từ pool online; số này là đề xuất quản trị chưa cấu hình/triển khai trong bốn manifest. Kueue không được giả định tự nhân GPU hoặc thay admission/RBAC; không để batch job chiếm slot warm/surge dành cho serving.

## 6. Bốn manifest và contract readiness

| File | Resource chính | Mục đích |
|---|---|---|
| [00-platform.yaml](manifests/00-platform.yaml) | Namespace, ResourceQuota, ConfigMap | Quota nguyên GPU, giới hạn crop/batch, model version/checksum |
| [10-inference.yaml](manifests/10-inference.yaml) | Deployment, Service, PDB | Một GPU/pod, spreading theo node, rollout maxSurge 1/maxUnavailable 0 |
| [20-io-tiers.yaml](manifests/20-io-tiers.yaml) | Hai Deployment và API Service | API/writer min hai pod, connection secret reference, probes |
| [30-autoscaling.yaml](manifests/30-autoscaling.yaml) | Ba HPA autoscaling/v2 | Arrival/queue metrics, floor và giới hạn scale |

**Readiness contract bắt buộc khi xây image:** `/startupz` và `/readyz` chỉ trả 200 sau fetch artifact, verify SHA/schema lớp, load weights lên CUDA và chạy warmup thành công. Trước đó 503; GPU context/model lỗi phải về NotReady. `/livez` chỉ kiểm process/event loop, không khởi động lại pod chỉ vì queue đang cao. Startup probe có budget 60 s, lớn hơn cold planning 20 s; readiness bị startup probe chặn tới khi startup thành công. Khi nhận SIGTERM: ngừng nhận task mới, bỏ Ready, hoàn tất hoặc NACK task theo deadline rồi kết thúc trong grace 30 s. ACK chỉ sau kết quả đã commit.

Đây là **manifest thiết kế**, không phải bằng chứng các endpoint đang chạy. Image `example.invalid/...:cp5`, MODEL_URI/SHA có `REPLACE...` là chỗ cần thay bằng artifact có digest đã kiểm chứng; không tồn tại image production được tự nhận là đã publish. Secret `logix-connections` chỉ được tham chiếu, không có secret thật trong repo. Cần xây ứng dụng, broker/DB, TLS/auth, registry, metrics adapter, lịch prewarm và qualify GPU trước triển khai. Không chạy `kubectl apply` hoặc cấp tài nguyên có phí trong CP5. Checker parse YAML không chứng minh image/probe/adapter hoạt động hoặc API server chấp nhận schema; phải server-side dry-run và test readiness thực khi có cluster.

## 7. Failure modes riêng của LogiX-VN

| Hỏng | Phát hiện | Phản ứng |
|---|---|---|
| Camera mờ/nhãn bị che/đổi ánh sáng làm sai tuyến | Quality reject theo camera, confidence, kiểm toán nhãn thật và tỷ lệ sai tuyến | Chặn auto-route, chụp lại/kiểm tra thủ công; sửa camera hoặc cập nhật model |
| Crop/batch vượt VRAM 4 GB | OOM counter, GPU allocated/reserved memory, lỗi theo model version | Chặn payload quá cỡ, giảm batch theo cấu hình đã benchmark, NotReady khi CUDA/model lỗi; retry hữu hạn rồi DLQ |
| Gửi lại cùng parcel/frame vì timeout hoặc consumer crash | Duplicate key và redelivery metric | Unique key `(parcel_id, frame_version, model_version)`, transactional upsert, ACK sau commit; actuator chống lặp theo parcel/action ID riêng |
| Burst trong khi GPU Starting, ảnh đã quá deadline | Oldest queue age, deadline miss, pending/ready và startup histogram | Pre-warm, giữ một dự phòng, giảm nhịp camera/429; ảnh trễ sang nhánh thủ công thay vì báo thành công đúng hạn |
| Model/checksum/nhãn không khớp bộ chia tuyến | Startup SHA/schema check, canary trên bộ holdout, disagreement theo phiên bản | Không Ready, dừng rollout/rollback đồng bộ nhãn; cô lập kết quả lỗi |

Lưu metadata cùng model version và correlation ID để truy nguồn quyết định. Khi broker/DB lỗi, không ACK trước commit; DLQ hữu hạn và dashboard theo camera để không một camera lỗi làm nghẽn toàn bộ. PDB bảo vệ gián đoạn tự nguyện, không ngăn GPU/node chết thật; cần kiểm thử mất một node ở peak và drain/replay idempotent. Các cơ chế này là yêu cầu thiết kế, chưa được chạy fault injection production.

## 8. Chi phí, phương án rẻ hơn và cổng kiểm định

**Đơn giá quy ước, không phải báo giá thị trường:** 0,10 USD/GPU-giờ phân bổ cho GPU node, 0,02 USD/pod-giờ cho API/writer, 0,20 USD/giờ gộp broker/DB/storage/network. Đây là input bài toán budget nội bộ chưa được đo hoặc mua; cần thay bằng cost thực và kiểm tra không tính trùng host CPU trong GPU node. Nếu sở hữu phần cứng, phải tính cả khấu hao slot nhàn rỗi/điện/node/control plane; không coi cost theo pod active là toàn bộ TCO của cụm 7 GPU.

| Kịch bản GPU | GPU-giờ/ngày | GPU USD/ngày |
|---|---:|---:|
| Min warm 2 GPU cả ngày | 2×24 = 48 | 4,80 |
| Peak vận hành 4 GPU cả ngày | 4×24 = 96 | 9,60 |
| Lịch lý tưởng 20 h min + 4 h peak | 2×20 + 4×4 = 56 | 5,60 |

Với lịch lý tưởng này: API `2×20+9×4=76 pod-h` giá 1,52 USD; writer `2×20+6×4=64 pod-h` giá 1,28 USD; dịch vụ phụ `24×0,20=4,80 USD`. Tổng `5,60+1,52+1,28+4,80 = 13,20 USD/ngày`. Chia 34.560.000 request/ngày:

```text
GPU-only USD / 1000 request = 5.6/34560000×1000 = 0.000162037037
Tổng mô hình USD / 1000 request = 13.2/34560000×1000 = 0.000381944444
```

`cost.usd_per_1k_requests` trong YAML dùng tổng mô hình, không chỉ GPU. Các con số nhỏ vì tải giả định rất lớn và đơn giá quy ước thấp, không phải báo giá production. Lịch hình chữ nhật chưa cộng prewarm 120 s, scale-down stabilization 300 s, step-down theo HPA, retry, rollout hoặc chi phí slot vật lý dự phòng. Dự trù ít nhất 20% ngoài mô hình (15,84 USD/ngày theo giả định) và tính lại bằng timeline/giá thật; không nói 13,20 là hóa đơn chắc chắn. Nếu lưu tất cả crop 4 KiB theo tải trung bình thì payload khoảng 141,56 GB/ngày, có thể làm ngân sách storage/network 0,20 USD/h không còn phù hợp. Đề xuất lưu metadata, chỉ sample 1% crop (~1,42 GB/ngày) cộng ca lỗi theo quota/retention; cần xem lại giá và chính sách dữ liệu trước dùng thật.

**Phương án rẻ hơn:** min 1 GPU, peak 3 GPU, giữ các giả định IO và giá khác. GPU-giờ `1×20+3×4=32`, giá 3,20 USD/ngày; tổng 10,80 USD/ngày, tiết kiệm 2,40 USD/ngày (18,18% tổng hoặc 42,86% GPU). Đổi lại mất một pod GPU lúc nền sẽ dừng phục vụ; tại peak mất một pod không còn target-util headroom để đáp ứng sizing. Chỉ dùng cho demo/offline hoặc chấp nhận retry/chờ lâu hơn. Với cách định giá này, khi tổn thất kỳ vọng do giảm khả dụng lớn hơn 2,40 USD/ngày thì tiền tiết kiệm không bù được; chưa đo giá trị tổn thất nên không tự tuyên bố phương án nào tối ưu kinh doanh.

**Cổng kiểm định trước production:** đánh giá accuracy/độ lệch dữ liệu kiện thật; benchmark end-to-end batch nhỏ tại 400/2.000 rps; xác nhận p95 ≤500 ms, success ≥99,9% và DB/broker ổn định; đo cold full pod/node và peak VRAM; xác nhận probe không Ready trước warmup; thử metric mất, node chết, OOM, retry trùng và rollout; đo X từng tầng để thay các giả định trong YAML. Nếu không đạt, giảm ingress hoặc tính lại sizing/SLO và giá, không nhận việc checker xanh là deploy thành công.

## Nguồn và tái lập

- [Hướng dẫn S3](../../docs/s3-design.md), [design.yaml](design.yaml), [S1 export](../../results/s1.json), [S2 export](../../results/s2.json), [OPTIMISE](../s1/OPTIMISE.md), [FINDINGS](../s2/FINDINGS.md).
- [Kubernetes GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/), [probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/), [HPA](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/): cấu hình tài nguyên, readiness/startup và external metrics.
- [NVIDIA time-slicing](https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/latest/gpu-sharing.html), [MIG supported GPUs](https://docs.nvidia.com/datacenter/tesla/mig-user-guide/latest/supported-gpus.html): giới hạn chia sẻ/cách ly và phần cứng hỗ trợ.
- [Kueue ClusterQueue](https://kueue.sigs.k8s.io/docs/concepts/cluster_queue/): quota quản trị cho workload offline, không phải cơ chế scale serving trong bốn manifest.

Chạy từ root: `python run.py s3 check`, `python run.py status`, `python run.py grade`. Đây là self-check script; TA chấm tính hợp lý, phần giả định, seed ẩn và vấn đáp. Học viên đã đọc duyệt CP5 và yêu cầu commit/push; tự nộp link repo lên LMS bằng tài khoản học viên.
