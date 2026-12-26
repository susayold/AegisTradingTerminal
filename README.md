# Aegis Trading Fair Value & Risk Terminal

[Tải báo cáo Power BI](PowerBI-review.zip) · [Hướng dẫn và giả định](PowerBI/README.md) · [Kết quả kiểm tra DAX](PowerBI/desktop-results.json)

Aegis là terminal hỗ trợ quyết định cho FX Forward và NDF. Ứng dụng so sánh giá thị trường với fair value dựa trên discount factors, đo executable edge sau chi phí, chạy stress/risk và lưu Decision Journal có thể replay.

> Decision support, not investment advice. Aegis không kết nối broker, không gửi lệnh và không xuất BUY/SELL.

## Điểm chính

- Quy ước chuẩn `BASE/QUOTE`; `USD/VND = VND cho 1 USD`.
- Deliverable Forward và NDF có settlement logic riêng.
- Ba trụ cột: Opportunity, Risk và Evidence quality.
- Trạng thái duy nhất: `PASS`, `WARN`, `FAIL`; sample data luôn là `SIMULATION`.
- Risk operating terminal với 95 KPI/11 nhóm, 28 risk cases, limit utilization, concentration, sensitivity heatmap, reverse stress và historical VaR/Expected Shortfall.
- Data-quality checks, source lineage, official macro/news adapters và LM Studio optional.
- Decision Command hiển thị status, confidence, max safe notional, binding constraint, top blocker, next best action và điều kiện đổi trạng thái.
- Market snapshot có vòng đời `STAGED → APPROVED → ACTIVE → SUPERSEDED`; chỉ một version ACTIVE điều khiển dashboard.
- Scenario Studio, hedge alternatives, counterfactual sizing, four-eyes risk override, official event alerts và model registry.
- Journal lưu alternative hypothesis, expected path, owner, review date, policy/model/snapshot version và outcome để replay/backtest.
- Next.js dark terminal + FastAPI + SQLite, chạy local trên Windows.

## Chạy nhanh

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\Setup-Aegis.ps1
.\scripts\Start-Aegis.ps1
```

Mở `http://127.0.0.1:3000`. API docs ở `http://127.0.0.1:8010/docs`. API dùng port 8010 để không xung đột với AegisRisk360.

## Kiểm thử

```powershell
.\scripts\Test-Aegis.ps1
```

## Cấu trúc

- `packages/aegis_domain`: calculation, risk, data quality và decision rules độc lập.
- `services/api`: FastAPI, SQLite, journal, imports, news/AI và exports.
- `apps/web`: Next.js terminal.
- `data/sample`: dữ liệu minh họa synthetic, không phải market quote thực.
- `docs`: kiến trúc, assumptions, data dictionary và hướng dẫn người dùng.

Danh mục KPI/risk case và định nghĩa dashboard: `docs/KPI_RISK_CATALOG_VI.md`.

Luồng BA, acceptance rules và cách đo business value: `docs/PRODUCT_VALUE_AND_BA_FLOWS_VI.md`.

## Nguồn dữ liệu

Executable bid/ask phải đến từ broker hoặc file người dùng kiểm chứng. SBV, ECB, New York Fed, FRED và GDELT là nguồn reference/context; chúng không tự động trở thành executable quote.
