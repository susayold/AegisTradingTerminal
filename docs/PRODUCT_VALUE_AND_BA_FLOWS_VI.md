# Aegis Decision Operating System — business value và luồng nghiệp vụ

## 1. Mục tiêu sản phẩm

Aegis biến một phép định giá FX Forward/NDF thành quy trình quyết định có kiểm soát. Sản phẩm không dự đoán chắc chắn lợi nhuận, không kết nối broker, không gửi lệnh và không phát BUY/SELL. Giá trị thật nằm ở việc giảm quyết định dựa trên dữ liệu sai, chuẩn hóa risk review, làm rõ chi phí thực thi và tạo bằng chứng có thể replay.

## 2. Decision Command

Mọi phân tích phải trả lời ngay bảy câu hỏi:

1. Trạng thái hiện tại là PASS, WARN hay FAIL?
2. Confidence của evidence là bao nhiêu và bị trừ vì lý do gì?
3. Executable edge còn bao nhiêu sau spread, fees, funding, slippage và liquidity?
4. Max safe notional là bao nhiêu?
5. Constraint nào đang binding?
6. Top blocker và next best action là gì?
7. Điều kiện dữ liệu/risk nào sẽ làm đổi trạng thái?

Synthetic/reference data không thể tạo trade-ready PASS. Risk override không tự nâng status và không thay đổi calculation result.

## 3. Luồng BA end-to-end

```mermaid
flowchart LR
    A["Import CSV/XLSX hoặc nhập tay"] --> B["Validate schema, convention, timestamp, quote và source"]
    B -->|"Có HIGH/CRITICAL"| C["Reject observation / giữ snapshot STAGED"]
    B -->|"Đạt"| D["Tạo versioned snapshot STAGED"]
    D --> E["Data owner APPROVE"]
    E --> F["Risk owner ACTIVATE"]
    F --> G["Pricing + fair-value band + executable edge"]
    G --> H["Risk KPI + scenarios + reverse stress + limits"]
    H --> I["Decision Command: PASS/WARN/FAIL"]
    I --> J["So sánh sizing, counterfactual và hedge alternatives"]
    J --> K["Lưu Decision Journal với lineage"]
    K --> L["Official event / data freshness / review alerts"]
    L --> M["Record outcome, replay và model monitoring"]
    M --> G
```

## 4. Luồng exception/override

```mermaid
sequenceDiagram
    participant U as Analyst
    participant A as Aegis
    participant R as Independent reviewer
    U->>A: Gửi override gồm limit, reason, owner, expiry, policy version
    A-->>U: REQUESTED; calculation/status không đổi
    R->>A: Review APPROVED hoặc REJECTED
    A-->>R: Chặn self-approval bằng four-eyes control
    A-->>U: Hiển thị override và expiry trong audit trail
    Note over A: Override hết hạn tự được biểu diễn EXPIRED
```

## 5. KPI đo chất lượng quyết định

### Outcome KPI

- Avoided loss proxy: tổng planned/stress loss của các case FAIL bị dừng; đây là proxy, không khẳng định loss thực sự đã tránh.
- Realized minus expected edge (bps), theo pair/tenor/source/model version.
- Fair-value-band coverage và absolute model error (bps).
- Stress exceedance: tỷ lệ realized adverse move vượt scenario đã lưu.
- Drawdown after decision, hit target before stop, time-to-invalidation và time-to-convergence.

### Process KPI

- Decision cycle time từ active snapshot tới journal save.
- Outcome completion rate; case overdue review; replay success rate.
- Tỷ lệ quyết định có thesis, alternative hypothesis, invalidation, owner và review date đầy đủ.
- Tỷ lệ WARN/FAIL được xử lý trước review SLA; override volume, approval rate, expiry breach và self-approval blocks.
- Tỷ lệ case sử dụng active executable snapshot thay vì SIMULATION/reference.

### Data/model KPI

- Active snapshot freshness, accepted/rejected rows, stale rate, duplicate rate, crossed quote rate và cross-source dispersion.
- Source availability, ingest latency, curve/tenor coverage và validated convention coverage.
- Model validation overdue, version fragmentation, drift của model error và band calibration.
- Historical risk observation coverage; correlation validation coverage; diversification credit luôn bằng 0 khi evidence thiếu.

### Product-value KPI

- Rework hours avoided = số case replay/export tự động × baseline thời gian lập hồ sơ thủ công.
- Review time saved = baseline review duration − duration có Decision Command.
- Evidence completeness uplift = completeness hiện tại − baseline.
- Risk breach interception rate = breach bị chặn trước khi journal approval / tổng breach phát hiện.
- Data incident containment = snapshot lỗi không được activate / tổng snapshot lỗi.

Không gán sẵn “tăng Y% lợi nhuận”. Sau 8–12 tuần sử dụng, baseline và cohort theo pair/tenor phải được đo để ước lượng tác động có confidence interval.

## 6. Acceptance rules

- Chỉ một snapshot ACTIVE; activate version mới tự chuyển version cũ thành SUPERSEDED.
- Snapshot có HIGH/CRITICAL finding không được approve.
- Snapshot OFFICIAL/PUBLIC/SYNTHETIC giữ mode SIMULATION/reference; không tạo trade-ready PASS.
- Pair chưa validated convention bị khóa pricing.
- Decimal truyền bằng string; timestamp UTC ISO-8601; contract dates giữ calendar date.
- AI context có citation, không sửa pricing/risk/status và không nâng kết quả lên PASS.
- Four-eyes: requester không được tự duyệt override.
- Journal lưu model version, policy version, snapshot id và inputs đủ để replay.
- Không có BUY/SELL trong API/UI nghiệp vụ.
