# Kiến trúc Aegis

## Mục tiêu

Aegis là ứng dụng local single-user để hỗ trợ quyết định FX Forward/NDF. Calculation engine độc lập khỏi FastAPI và React; UI chỉ hiển thị cùng một kết quả và calculation trace, không có “shadow calculation”. Không có broker connection hoặc order routing.

```mermaid
flowchart LR
    UI["Next.js terminal"] --> API["FastAPI /api/v1"]
    API --> DOMAIN["aegis_domain"]
    API --> DB["SQLite WAL"]
    API --> ADAPTERS["Official/reference adapters"]
    API -. optional .-> LM["LM Studio localhost"]
    DOMAIN --> PRICE["Forward + NDF pricing"]
    DOMAIN --> RISK["Scenario, VaR/ES, reverse stress"]
    DOMAIN --> RULES["Data quality + PASS/WARN/FAIL"]
```

## Ranh giới tin cậy

- `BROKER`/`USER`: có thể kiểm soát executable bid/ask nếu provenance được xác nhận.
- `OFFICIAL`/`PUBLIC`: chỉ là fixing, reference rate, macro hoặc context; không giả làm executable quote.
- `SYNTHETIC`: luôn có nhãn `SIMULATION`, không tạo trade-ready `PASS`.
- News/article là untrusted input. AI chỉ nhận title, snippet ngắn, URL; output phải qua JSON schema và có citation.
- CORS chỉ chấp nhận localhost. Upload chỉ nhận CSV/XLSX, tối đa 5 MB theo mặc định.

## Thành phần

- `packages/aegis_domain`: immutable domain models, Decimal, pricing, data-quality, risk, portfolio, decision policy.
- `services/api`: endpoints versioned, adapters, persistence, audit events, exports.
- `apps/web`: dark terminal tiếng Việt; summary-first theo Opportunity/Risk/Evidence.
- `alembic`: versioned schema. SQLite bật WAL, foreign keys và busy timeout.
- `data/sample`: dữ liệu học tập tách khỏi `data/local`.

## Luồng quyết định

1. Nạp quote và metadata nguồn.
2. Validate convention, timestamp, quote, curve, source và tenor.
3. Tính fair forward/PV/range và executable edge đúng phía bid/ask.
4. Chạy scenario, sensitivities, limit checks và historical risk khi đủ quan sát.
5. Rule engine trả `PASS`, `WARN` hoặc `FAIL` theo ba trụ cột.
6. Decision Journal lưu snapshot, model version, thesis/invalidation và cho phép replay/export.

## Decision OS update

- Market observations được persist theo lineage và gom thành versioned snapshot. Vòng đời: `STAGED → APPROVED → ACTIVE → SUPERSEDED`; chỉ một snapshot ACTIVE.
- `Decision Command` kết hợp calculation result với sizing constraints để trả status, confidence, max safe notional, blocker, action và status-change conditions.
- Governance persistence gồm model registry, official event calendar và four-eyes risk override có expiry/audit trail.
- Pytest khởi tạo database/upload directory riêng trong thư mục tạm trước khi import API modules; test không chạm dữ liệu vận hành.
- `Start-Aegis.ps1` chạy Alembic upgrade idempotent trước khi khởi động API/web.

## Phi chức năng

- Decimal đi qua API dưới dạng string; timestamp UTC ISO-8601; contract date là calendar date.
- AI failure không làm pricing/risk ngừng hoạt động.
- Mọi thay đổi persisted quan trọng có audit event.
- Backup sử dụng SQLite backup API để tạo snapshot nhất quán khi WAL đang hoạt động.
