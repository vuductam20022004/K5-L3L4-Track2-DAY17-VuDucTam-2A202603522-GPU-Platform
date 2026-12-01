# S1 — Stack GPU của máy thực hành

> Vũ Đức Tâm — MSSV 2A202603522.

## 1. Môi trường đã xác nhận

Nguồn chính: [results/env.json](../../results/env.json), [results/local.json](../../results/local.json) và [benchmark baseline](../../results/s1/bench_baseline.json).

| Tầng | Giá trị trên máy | Vai trò |
|---|---|---|
| Phần cứng | NVIDIA GeForce RTX 2050, VRAM 4096 MiB | Thực thi các kernel GPU, lưu tensor và trọng số trên VRAM |
| Kiến trúc GPU | Compute capability 8.6, tương ứng `sm_86` | Xác định mã kernel GPU có thể thực thi |
| Hệ điều hành | Windows 11, AMD64 | Môi trường chạy Python và driver |
| Driver NVIDIA | 555.97 | Cung cấp giao tiếp giữa phần mềm CUDA và GPU |
| CUDA runtime của PyTorch | 12.4, từ `torch.version.cuda` | Hỗ trợ thực thi CUDA của wheel đang dùng |
| cuDNN | `torch.backends.cudnn.version()` trả về `90100` | Thư viện các toán tử mạng nơ-ron mà PyTorch sử dụng |
| Python | 3.12.13 trong `.venv` | Chạy CLI và code pipeline |
| Framework | PyTorch `2.6.0+cu124` | Tensor, autograd, optimizer và thực thi GPU |
| Thư viện model | torchvision `0.21.0+cu124` | ResNet-18, dữ liệu và transforms |
| Ứng dụng | `lab/s1/pipeline.py`, ResNet-18 với 10 lớp | Train một epoch và inference theo batch |

Quan hệ gọi từ ứng dụng xuống phần cứng:

```text
ResNet-18 / pipeline.py
    → torchvision 0.21.0 + PyTorch 2.6.0
    → CUDA runtime 12.4 / cuDNN
    → NVIDIA driver 555.97
    → RTX 2050, compute capability 8.6
```

Trong quá trình chuẩn bị đã cài wheel CUDA của PyTorch vào `.venv`; không cài thêm CUDA Toolkit độc lập. PyTorch đã thực hiện được phép nhân ma trận và một lượt forward ResNet-18 trên GPU. Benchmark baseline sau đó cũng ghi `device: cuda` và `valid: true`.

Kiểm tra thêm bằng `torch.cuda.get_arch_list()` cho kết quả:

```text
sm_50, sm_60, sm_61, sm_70, sm_75, sm_80, sm_86, sm_90
```

Wheel đang cài có hỗ trợ `sm_86`, phù hợp compute capability đã đọc từ GPU.

## 2. Wheel yêu cầu CUDA vượt khả năng driver thì lỗi ở đâu?

Nếu driver không đáp ứng yêu cầu thực sự của runtime hoặc tính năng CUDA mà wheel sử dụng, quá trình khởi tạo CUDA hoặc thực thi GPU có thể thất bại. Một lỗi điển hình là `cudaErrorInsufficientDriver` / `CUDA driver version is insufficient for CUDA runtime version`; tính năng đòi driver mới hơn cũng có thể trả về `cudaErrorCallRequiresNewerDriver`. Lỗi thuộc quan hệ tương thích **runtime–driver**, không phải do dữ liệu ảnh hoặc cấu trúc ResNet-18. [NVIDIA CUDA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__TYPES.html)

Cần đối chiếu mức driver tối thiểu và tính năng được dùng, thay vì so sánh trực tiếp số phiên bản CUDA với số phiên bản driver. Một số phiên bản CUDA cùng họ major có cơ chế minor-version compatibility, nhưng có giới hạn, đặc biệt với tính năng mới và PTX. [NVIDIA CUDA Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html)

Cách xử lý là dùng wheel phù hợp driver hoặc cập nhật driver theo yêu cầu của runtime. Trên máy thực hành, cặp driver 555.97 và wheel `cu124` đã được xác nhận bằng thực thi GPU và benchmark; không ghi nhận lỗi tương thích này.

## 3. Image chỉ build cho `sm_90` chạy trên GPU này ra sao?

GPU thực hành có compute capability **8.6**, trong khi `sm_90` là đích **9.0**. Nếu các kernel trong image chỉ chứa cubin `sm_90`, không có mã kernel khác phù hợp, GPU `sm_86` không thể thực thi các kernel đó. Chương trình có thể vẫn khởi động ở phần CPU nhưng thất bại khi gọi GPU, ví dụ `cudaErrorNoKernelImageForDevice` / `no kernel image is available for execution on the device`. [NVIDIA Runtime API](https://docs.nvidia.com/cuda/cuda-runtime-api/group__CUDART__TYPES.html)

PTX có khả năng tương thích theo chiều tiến tới GPU mới hơn; PTX đích 9.0 không giúp chạy ngược trên GPU 8.6. Cần dùng hoặc build lại image có mã kernel phù hợp `sm_86`, hay PTX có đích phù hợp để driver biên dịch cho GPU này. [NVIDIA Ampere Compatibility Guide](https://docs.nvidia.com/cuda/ampere-compatibility-guide/index.html)

Đây là tình huống giả định theo câu hỏi của lab, không phải lỗi đã tái hiện trên máy. Wheel PyTorch hiện tại chứa `sm_86` và đã chạy thành công.

## 4. Lệnh đọc lại thông tin

Chạy từ root repo trong PowerShell:

```powershell
$env:PYTHONUTF8 = '1'
nvidia-smi
.\.venv\Scripts\python.exe -c "import torch,torchvision; print(torch.__version__, torchvision.__version__); print(torch.version.cuda, torch.backends.cudnn.version()); print(torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0)); print(torch.cuda.get_arch_list())"
```

Không cần chạy lại benchmark baseline để đọc các thông tin này. Giữ các file JSON gốc làm bằng chứng.
