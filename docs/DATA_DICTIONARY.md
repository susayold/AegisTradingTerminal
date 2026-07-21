# Data dictionary

## Contract và convention

| Field | Type | Ý nghĩa / kiểm soát |
|---|---|---|
| `pair` | string | `BASE/QUOTE`, uppercase; phải khớp hai currency. |
| `direction` | enum | `LONG_BASE` hoặc `SHORT_BASE`. |
| `notional_base` | decimal string | Notional của base currency, phải dương. |
| `contract_rate` | decimal string | Agreed forward/fixing rate theo quote convention. |
| `trade_date`, `value_date`, `maturity_date` | date | Calendar date; thứ tự thời gian được validate. |
| `settlement_type` | enum | `DELIVERABLE` hoặc `NDF`. |
| `fixing_source` | string | Nguồn fixing chính thức/đã thỏa thuận cho NDF. |
| `fixing_date`, `settlement_date` | date | Dates riêng của NDF. |
| `settlement_currency` | ISO code | Phải là base hoặc quote currency trong MVP. |
| `day_count` | string | Ví dụ `ACT/365F`, `ACT/360`. |
| `compounding` | string | Convention curve; sample dùng `SIMPLE`. |

## Market data snapshot

| Field | Type | Ý nghĩa / kiểm soát |
|---|---|---|
| `spot_bid`, `spot_ask` | decimal string | Executable nếu source là verified broker/user. `bid <= ask`. |
| `forward_bid`, `forward_ask` | decimal string | Outright forward quote; không phải forward points. |
| `base_discount_factor`, `quote_discount_factor` | decimal string | DF theo maturity và valuation timestamp. |
| `basis_bps`, `liquidity_bps` | decimal string | Model/liquidity adjustments có lineage. |
| `cross_source_dispersion_bps` | decimal string | Mức không thống nhất giữa nguồn. |
| `observed_at` | UTC timestamp | Thời điểm quan sát. |
| `effective_at` | UTC timestamp | Thời điểm observation có hiệu lực. |
| `ingested_at` | UTC timestamp | Thời điểm vào Aegis. |
| `expires_at` | UTC timestamp | Sau thời điểm này dữ liệu bị stale. |
| `source_kind` | enum | `BROKER`, `USER`, `OFFICIAL`, `PUBLIC`, `SYNTHETIC`. |
| `source_name`, `source_url` | string | Lineage để audit/replay. |

## Output

| Field | Type | Ý nghĩa |
|---|---|---|
| `fair_forward` | decimal string | Par forward từ discount factors và basis. |
| `fair_value_low/high` | decimal string | Uncertainty band. |
| `present_value_quote` | decimal string | Discounted PV theo quote currency. |
| `executable_edge_bps` | decimal string | Edge sau spread và costs. |
| `breakeven_rate` | decimal string | Rate làm executable edge về 0 theo assumptions. |
| `fx_delta`, `curve_pv01`, `basis_pv01` | decimal string | First-order sensitivities. |
| `status` | enum | Chỉ `PASS`, `WARN`, `FAIL`. |
| `quality_findings` | array | Code, severity, field và thông điệp. |
| `calculation_trace` | array | Công thức/input trace dùng chung với Decision view. |

## Journal và evidence

| Field | Type | Ý nghĩa |
|---|---|---|
| `thesis` | text | Lý do ra quyết định. |
| `invalidation_condition` | text | Điều kiện vô hiệu hóa thesis. |
| `snapshot_json` | JSON | Market/contract/context đúng thời điểm lưu. |
| `result_json` | JSON | Valuation/risk/decision output đã lưu. |
| `model_version` | string | Phiên bản dùng để replay/audit. |
| `outcome_rate`, `outcome_pnl` | decimal string | Kết quả realized sau horizon. |
| `content_hash` | SHA-256 | Dedupe news metadata/snippet. |
| `analysis_json` | schema JSON | AI context optional, citations bắt buộc. |

## Governed snapshot, model và exception

| Field | Type | Ý nghĩa |
|---|---|---|
| `market_snapshot.status` | enum | `STAGED`, `APPROVED`, `ACTIVE`, `SUPERSEDED`. |
| `market_snapshot.mode` | enum | `LIVE` chỉ khi accepted observations đều là `BROKER`/`USER`; còn lại `SIMULATION`. |
| `quality_summary_json` | JSON | Accepted/rejected, HIGH/CRITICAL/warning và source kinds của version. |
| `is_active` | boolean | Chỉ một version được phép active; version cũ tự supersede. |
| `decision_type` | enum | `NEW_EXPOSURE`, `HEDGE`, `REDUCE`, `ROLL`, `NO_ACTION`. |
| `confidence` | integer 0–100 | Evidence confidence; không phải xác suất lợi nhuận. |
| `alternative_hypothesis`, `expected_path` | text | Giả thuyết đối nghịch và đường đi kỳ vọng để review bias. |
| `review_date`, `owner` | date/string | SLA review outcome và người chịu trách nhiệm. |
| `snapshot_id`, `policy_version` | string | Data/policy lineage cho replay. |
| `risk_override.status` | enum | `REQUESTED`, `APPROVED`, `REJECTED`, `EXPIRED`; requester không tự approve. |
| `model_registry.status` | enum | `DRAFT`, `VALIDATED`, `RESTRICTED`, `RETIRED`. |
| `official_event.materiality` | enum | `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`; dùng để kích hoạt event review. |
