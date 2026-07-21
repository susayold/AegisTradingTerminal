# Model assumptions và giới hạn

## Quotation và định giá

- Cặp tiền luôn ở dạng `BASE/QUOTE`: `USD/VND` là số VND cho 1 USD.
- Fair forward point-in-time: `F = S_mid × DF_base / DF_quote × exp(basis × T)`.
- PV deliverable theo quote currency: `direction × notional_base × DF_quote × (F_fair − K) − fees`.
- `LONG_BASE` vào giá ask; `SHORT_BASE` vào giá bid. Mid chỉ để attribution/reference.
- Fair-value band là uncertainty range từ liquidity, basis và cross-source dispersion; không phải confidence interval được hiệu chỉnh thống kê.
- Curve PV01 bump từng curve 1 bp; basis PV01 bump basis 1 bp. MVP dùng zero-rate bump quy đổi từ discount factor.

## NDF

- NDF bắt buộc có fixing source, fixing date, settlement date, settlement currency và disruption fallback.
- Cash settlement quote currency: `direction × N × (fixing − K)`.
- Nếu settlement bằng base currency, số tiền quote được chia cho fixing.
- Disruption fallback mặc định `MANUAL_REVIEW`; terminal không tự suy đoán fixing thay thế.

## Opportunity

Executable edge trừ half-spread thực thi, slippage, funding, other costs và fee phân bổ. Edge-to-noise dùng liquidity và source dispersion như chỉ báo chẩn đoán, không phải probability of profit.

## Risk

- Scenario là full revaluation với spot, curve, basis, spread và slippage shocks.
- Historical ES mặc định 97,5%; VaR 99% để đối chiếu. Dưới 250 observation hữu hạn: `Unavailable`; nên dùng ít nhất 500.
- MVP áp empirical spot shocks cho historical risk. Không cấp diversification credit khi chưa có correlation history được validate.
- Reverse stress MVP là linear FX delta; kết quả ghi rõ curve/basis/liquidity giữ nguyên.
- Portfolio aggregation là conservative gross/net exposure theo currency, tenor, counterparty, venue và settlement type.

## Decision policy

- `FAIL`: edge sau chi phí không dương, risk breach, convention/data lỗi trọng yếu.
- `WARN`: edge headroom thấp, reference/synthetic data, uncertainty cao hoặc official event sắp xảy ra.
- `PASS`: edge qua threshold, toàn bộ limit đạt và evidence đủ chất lượng.
- Chỉ `BROKER`/`USER` verified mới có thể `trade_ready=true`. AI không được nâng trạng thái hoặc thay đổi calculation.

## Giới hạn MVP

- Sample curves là discount factors minh họa, chưa phải bootstrap multi-node từ instrument thị trường.
- Calendar/day-count fields được lưu trong convention; holiday engine đầy đủ và fixing disruption workflow cần bổ sung dữ liệu lịch được cấp phép.
- Không có paid market data, counterparty credit valuation adjustment, collateral optimization hoặc order execution.
- Kết quả là decision support, not investment advice.
