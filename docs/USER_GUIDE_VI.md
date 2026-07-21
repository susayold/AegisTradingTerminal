# Hướng dẫn sử dụng Aegis

## Cài đặt và khởi động

Mở PowerShell tại thư mục dự án:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\Setup-Aegis.ps1
.\scripts\Start-Aegis.ps1
```

Terminal mở tại `http://127.0.0.1:3000`; OpenAPI tại `http://127.0.0.1:8010/docs`. Dừng bằng `.\scripts\Stop-Aegis.ps1`.

## Quy trình khuyến nghị

1. Chọn instrument ở watchlist. Kiểm tra quote convention và nhãn `SIMULATION`/source.
2. Đọc ba thẻ Opportunity, Risk, Evidence quality trước; trạng thái chỉ là `PASS`, `WARN`, `FAIL`.
3. Tab **Fair Value**: xem market versus fair, range, executable side và costs.
4. Tab **Risk**: xem stress loss, sensitivities, reverse stress và limit headroom.
5. Tab **P&L**: đọc attribution spot/carry/curve/basis/spread/fees/funding.
6. Tab **Trade Setup**: điều chỉnh notional/limits; Aegis không gửi lệnh.
7. Tab **Context**: refresh nguồn official; LM Studio không chạy vẫn dùng được pricing/risk.
8. Tab **Journal**: nhập thesis và invalidation, lưu snapshot, replay hoặc export evidence.

Mỗi journal record có link **PDF** để tải evidence report trực tiếp từ API. Nút PDF trên thanh công cụ vẫn dùng browser print cho màn hình phân tích hiện tại.

Khi ghi outcome, tab Journal tổng hợp model error, realized-versus-expected edge, fair-value-band coverage và tỷ lệ PASS/WARN/FAIL. Nếu chưa có outcome hợp lệ, chỉ số hiển thị `Unavailable` thay vì ước đoán.

## Import dữ liệu

CSV/XLSX tối đa 5 MB. Các cột tối thiểu của sample: `pair`, `spot_bid`, `spot_ask`, `forward_bid`, `forward_ask`, `base_discount_factor`, `quote_discount_factor`, `observed_at`, `effective_at`, `ingested_at`, `expires_at`, `source_kind`, `source_name`, `tenor`.

- Không dùng nguồn `PUBLIC`/`OFFICIAL` làm executable quote.
- Nếu cặp chưa có validated convention, pricing bị khóa bằng finding `CONVENTION_UNVALIDATED`.
- Sửa mọi row bị duplicate, crossed bid/ask, stale, scale sai hoặc source conflict trước khi dùng.

## LM Studio optional

Khởi động local server tương thích OpenAI tại `http://127.0.0.1:1234/v1`, sau đó đặt `AEGIS_LM_STUDIO_MODEL` trong `.env` nếu muốn cố định model. Health status hiển thị trên header. AI chỉ phân loại context; mọi assertion phải có source URL.

## Backup và restore

```powershell
.\scripts\Backup-Aegis.ps1
.\scripts\Restore-Aegis.ps1 -BackupPath .\data\local\backups\aegis-YYYYMMDD-HHMMSS.db
```

Restore chỉ chấp nhận file nằm trong thư mục `backups` của dự án. Dừng Aegis trước khi restore.

## Kiểm thử

```powershell
.\scripts\Test-Aegis.ps1
```

Script chạy unit/property/API tests, coverage gate 90%, TypeScript check và production build.

## Quy trình snapshot mới

1. Bấm **Import**, chọn CSV/XLSX.
2. File hợp lệ tạo snapshot `STAGED`; dashboard chưa thay đổi.
3. Bấm **Duyệt**. Snapshot có HIGH/CRITICAL finding sẽ bị chặn.
4. Bấm **Kích hoạt**. Version cũ chuyển `SUPERSEDED`; dashboard reload theo active snapshot.
5. Vào **Data & Models** để kiểm tra snapshot id, source mode, model version, alerts và official events.

## Năm không gian nghiệp vụ

- **Today**: Decision Command, risk radar và opportunity decomposition.
- **Analyze**: Fair Value, Risk Center, Scenario Studio, P&L và Trade Setup/counterfactual.
- **Portfolio**: exposure, concentration, sensitivities, limit utilization và hedge alternatives.
- **Data & Models**: snapshot lineage, data/model KPIs, source precedence, news/context và alerts.
- **Journal**: thesis, alternative hypothesis, invalidation, expected path, owner/review date, replay và outcome analytics.
