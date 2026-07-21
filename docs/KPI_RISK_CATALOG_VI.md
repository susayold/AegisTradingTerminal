# KPI & Risk Case Catalog

Tài liệu này mô tả measurement system của Aegis. Dashboard hiện xuất 95 KPI thuộc 11 nhóm và 28 risk cases. Số lượng được kiểm soát bằng automated test để tránh vô tình làm mỏng dashboard khi refactor.

> Tất cả threshold trong sample là provisional MVP operating thresholds. Chúng phải được phê duyệt và version hóa trước khi dùng dữ liệu thật.

## Vai trò KPI

- `HERO`: số cần thấy ngay để triage.
- `GUARDRAIL`: điều kiện có thể chặn hoặc hạ decision status.
- `DIAGNOSTIC`: dùng tìm driver và giải thích biến động.
- `DETAIL`: số bổ sung cho điều tra và audit.

Mỗi KPI bắt buộc có: `id`, label, category, value/unit, availability, status, formula, description, source, target, WARN/FAIL threshold, priority, polarity và scope. Decimal vẫn được truyền qua API dưới dạng string.

## 11 nhóm KPI

| Nhóm | Nội dung chính |
|---|---|
| Executive risk | Active cases, worst stress/equity, ES/equity, reverse-stress distance, gross exposure, limit headroom, evidence score |
| Opportunity & execution | Gross gap, executable edge, all-in cost, cost consumption, breakeven, fair-band width, edge/noise, carry/basis/PV |
| Market risk | FX delta, 1% delta impact, base/quote curve PV01, gross/net curve risk, basis PV01, MTM/equity |
| Tail risk & stress | VaR, ES, ES/VaR, sample depth, worst/best/combined stress, loss-case count, historical worst, reverse stress |
| Liquidity & funding | Spot/forward spread, liquidity adjustment, source dispersion, spread/slippage/funding costs, quote age/expiry, liquidity-only stress |
| Portfolio & concentration | Gross/net exposure, leverage, conservative stress, HHI, top counterparty/currency/tenor/venue, NDF share |
| Limits & capital | Risk/trade, stress, ES/VaR, counterparty and liquidity utilization; minimum headroom; breaches; post-stress capital |
| Data quality | Finding severity, validity, freshness, executable-source/convention/curve coverage, synthetic isolation, source agreement |
| Model risk | Model and curve versions, trace depth, correlation coverage, zero diversification credit, band calibration/model error availability |
| Settlement & operations | Deliverable/NDF definition, fixing horizon/source, disruption fallback |
| Decision quality | Trade-ready evidence, exceptions và policy state |

## Trạng thái

- KPI: `PASS`, `WARN`, `FAIL`, `UNAVAILABLE`.
- Risk case: `ACTIVE`, `WATCH`, `CLEAR`, `UNAVAILABLE`.
- `UNAVAILABLE` không được đổi ngầm thành 0 và không được coi là PASS.
- Sample/SYNTHETIC data không thể tạo trade-ready PASS.

## Risk case register

28 cases bao phủ các failure mode sau:

- Stress limit, reverse-stress breakpoint, ES/VaR tail thickness và history depth.
- Liquidity-only loss, all-in cost consumption, fair-band uncertainty và source dispersion.
- Stale/crossed quote, synthetic data, executable-source coverage, convention và curve mapping.
- Unvalidated correlation, counterparty/currency/tenor/NDF concentration.
- NDF fixing definition và disruption fallback.
- Basis risk, hidden gross curve PV01, official-event visibility, model drift và backtest coverage.
- Hard-limit breach và reward/risk policy.

Mỗi case chứa trigger, observed value, threshold, impact, prescribed action, evidence và horizon. Case giúp triage và điều tra; case không phát lệnh BUY/SELL.

## Hiển thị

- `Overview`: risk radar chỉ hiển thị ACTIVE/WATCH gần nhất.
- `Risk Center`: command bar, 30-day simulation trend, limit utilization, toàn bộ case register, category scorecard và KPI explorer.
- `Portfolio`: exposure table, concentration drill-down, sensitivity chart và portfolio/limit KPIs.
- `Scenarios`: market-versus-liquidity P&L, scenario matrix và risk-factor heatmap.
- `Data & Model`: data lineage, evidence, model, settlement và decision-governance KPIs.

## API

- `GET /api/v1/dashboard?pair=USD/VND`: payload đầy đủ cho terminal.
- `GET /api/v1/risk/kpis?pair=USD/VND`: KPI summary, category summary và KPI catalog.
- `GET /api/v1/risk/cases?pair=USD/VND`: case summary và risk-case register.

## Quy tắc chart trend

Trend 30 ngày trong MVP là deterministic illustrative backcast từ current synthetic snapshot. Nó luôn mang nhãn `SIMULATION`; không được trình bày như observed market history. VaR/ES thực chỉ khả dụng khi có tối thiểu 250 clean observations, khuyến nghị 500.
