# Checklist nộp bài — Vũ Đức Tâm — 2A202603522

Đối chiếu [SUBMISSION.md](../SUBMISSION.md).

## Các sản phẩm đã có và đã tự kiểm

- [x] Repo/root đúng mẫu tên `K5-L3L4-Track2-DAY17-VuDucTam-2A202603522-GPU-Platform`.
- [x] `submission/student.txt` đúng một dòng MSSV `2A202603522`; dự đoán S2 dùng 8 worker đã commit trước matrix và giữ nguyên.
- [x] [Báo cáo cá nhân](../report/individual/2A202603522_VuDucTam.md) đúng tên, có link bằng chứng CP1–CP5.
- [x] Có [STACK](s1/STACK.md), [OPTIMISE](s1/OPTIMISE.md), [FINDINGS](s2/FINDINGS.md), [DESIGN](s3/DESIGN.md), [design.yaml](s3/design.yaml) và 4 file manifest.
- [x] Có env/local, baseline/profile, 5 lượt thử ngoài baseline và export S1; dùng GPU local, không dùng fixture.
- [x] Có matrix, scaling, shard, hai policy sim và export S2 đầy đủ; giữ số đo, dự đoán và code trước đó.
- [x] Đã chạy `run.py s3 check`: 22/22; `run.py status`: 14/14; `run.py grade`: 67/67 điểm script ước tính. [score_public.json](../results/score_public.json).
- [x] Kiểm tra thêm sizing, Little, cold headroom, N+1 theo pod, chi phí, selector/probe/HPA/quota: [s3_validation.json](../results/s3_validation.json). Chỉ là kiểm tra tĩnh, chưa xác thực API server/runtime.
- [x] FROZEN nguyên vẹn; không sửa ngưỡng chấm, số đo raw hoặc dự đoán sau khi đo.
- [x] CP1–CP4 đã có lịch sử commit/push; CP4 chốt ở `43c85c9`.
- [x] File cấu hình chỉ tham chiếu Secret; không chứa key/token thật, `.venv`, dataset, checkpoint `.pt` hoặc trace lớn trong phần nộp.



67/67 là phần script công khai, không phải 100/100. Phần TA 33 điểm, seed ẩn và vấn đáp chưa chấm; ngưỡng GPU còn chưa hiệu chuẩn. Bonus chưa yêu cầu/thực hiện. CP5 là thiết kế; chưa xây/publish image ứng dụng, chưa cấp cluster hoặc xác nhận SLO production.
