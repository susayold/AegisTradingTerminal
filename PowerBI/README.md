# Aegis FX · Power BI

Ba trang phân tích giá kỳ hạn, rủi ro từng hợp đồng và bảy cú sốc tỷ giá. Với danh mục mẫu, spot giảm 5% làm giá trị danh mục giảm khoảng 5.999 USD khi giữ nguyên tỷ giá quy đổi ban đầu.

Dữ liệu lấy từ hai CSV trong data/sample. Hướng giao dịch lấy theo danh mục. Với hợp đồng mới, mô hình dùng giá ask khi mua và bid khi bán do dữ liệu mẫu thiếu giá ký kết lịch sử. Kỳ hạn được cộng theo tháng lịch từ ngày giao dịch cộng hai ngày. Kết quả minh họa chưa điều chỉnh ngày nghỉ. Các giá trị danh mục quy đổi về USD theo spot giữa giá mua và bán tại thời điểm ban đầu. Không cộng lãi lỗ của các kịch bản loại trừ nhau.

## Mở trên Power BI Desktop

1. Giải nén toàn bộ gói và mở Finance.pbip, giữ hai thư mục Finance.Report và Finance.SemanticModel cạnh tệp này.
2. Chọn Home → Refresh để nạp dữ liệu mẫu nhúng trong mô hình. Bộ lọc góc phải áp dụng riêng cho từng trang. Xóa bộ lọc để xem tất cả trường hợp.
3. Dữ liệu là ảnh chụp tại thời điểm dựng báo cáo. Để cập nhật từ mã nguồn, chạy python PowerBI/build.py ở thư mục gốc repo rồi mở lại và Refresh. Cần Python 3.12 trở lên.

## Đối chiếu

desktop-results.json chứa kết quả DAX thực tế sau Refresh trên bản kiểm thử Power BI Desktop. Chạy python PowerBI/verify.py để so sánh với dữ liệu nguồn và kiểm tra các trường dùng trong báo cáo. Khi thay dữ liệu, cần xuất lại kết quả DAX trước khi xác nhận phiên bản mới.
