# BrandGuard – Tổng kết dự án

## 1. Mục tiêu dự án

**BrandGuard** hỗ trợ phát hiện và đánh giá nguy cơ giả mạo thương hiệu trên Internet. Hệ thống tự động tạo các biến thể tên miền, kiểm tra hạ tầng mạng, thu thập dữ liệu website và phân tích mức độ tương đồng về nội dung, cấu trúc HTML và giao diện.

Kết quả được tổng hợp thành điểm rủi ro kèm các bằng chứng cụ thể, giúp người phân tích nhanh chóng xác định và điều tra những tên miền đáng ngờ. BrandGuard đóng vai trò hỗ trợ ra quyết định, không tự động kết luận một website là phishing.

## 2. Các chức năng đã hoàn thiện

### 2.1. Phát hiện tên miền giả mạo
- Tích hợp dnstwist để tự động tạo các biến thể tên miền có khả năng giả mạo thương hiệu.
- Chuẩn hóa, loại bỏ tên miền trùng lặp và hỗ trợ danh sách whitelist.
- Giới hạn số lượng tên miền cần kiểm tra và tiếp tục các phiên quét bị gián đoạn.
- Hỗ trợ chạy lại phiên quét và bỏ qua dữ liệu cache.

### 2.2. Kiểm tra hạ tầng mạng
- Kiểm tra các bản ghi DNS và khả năng phản hồi HTTP/HTTPS.
- Theo dõi chuỗi chuyển hướng và kiểm soát thời gian chờ.
- Hỗ trợ xử lý nhiều tên miền đồng thời.
- Chặn truy cập đến các địa chỉ IP nội bộ nhằm hạn chế rủi ro bảo mật.
- Lưu cache kết quả để giảm thời gian xử lý.

### 2.3. Thu thập dữ liệu website
- Kiểm tra website thương hiệu trước khi bắt đầu quét.
- Tích hợp Firecrawl Cloud và Firecrawl Self-hosted.
- Tự động chuyển sang Firecrawl Self-hosted khi dịch vụ Cloud gặp lỗi.
- Thu thập nội dung HTML, Markdown, liên kết, hình ảnh và ảnh chụp website.
- Sử dụng Playwright để render và chụp ảnh giao diện.
- Lưu trữ riêng dữ liệu website gốc và từng tên miền được kiểm tra.

### 2.4. Phân tích độ tương đồng
- Phân tích cấu trúc HTML bằng ssdeep, TLSH và cosine similarity.
- Phân tích nội dung văn bản bằng TF-IDF và character n-grams.
- So sánh giao diện website bằng perceptual hash.
- Nhận diện và đối chiếu logo bằng pHash và phân tích màu HSV.
- Ghi nhận các đặc trưng bị thiếu và tỷ lệ dữ liệu thu thập được để đảm bảo tính minh bạch của kết quả.

### 2.5. Đánh giá và phân loại rủi ro
- Tổng hợp kết quả từ các nhóm đặc trưng HTML, Text, Visual và Logo.
- Sử dụng bộ trọng số có thể tùy chỉnh.
- Tự động điều chỉnh trọng số khi một số đặc trưng không có dữ liệu.
- Phân loại tên miền thành bốn mức LOW, MEDIUM, HIGH và CRITICAL.
- Hỗ trợ trạng thái UNKNOWN khi không đủ dữ liệu đánh giá.
- Cung cấp lý do và bằng chứng cho từng kết quả phân loại.

### 2.6. Lưu trữ và quản lý dữ liệu
- Sử dụng SQLite để quản lý dữ liệu tập trung.
- Lưu lịch sử các phiên quét, kết quả kiểm tra mạng, dữ liệu website và điểm rủi ro.
- Quản lý snapshot riêng cho từng tên miền và phiên quét.
- Hỗ trợ cache dữ liệu, dọn dẹp kết quả hết hạn và xóa dữ liệu theo phiên quét.

### 2.7. Xuất báo cáo
- Hỗ trợ xuất báo cáo JSON, CSV và HTML.
- Cung cấp bảng xếp hạng tên miền theo mức độ rủi ro.
- Hiển thị các chỉ số phân tích và bằng chứng kỹ thuật.
- Tích hợp ảnh chụp website và kết quả đối chiếu logo.
- Tạo báo cáo tổng hợp giúp người phân tích dễ dàng theo dõi và đánh giá kết quả.

### 2.8. Giao diện Web
- Xây dựng giao diện quản lý bằng FastAPI và Uvicorn.
- Cho phép khởi tạo và theo dõi tiến trình quét trực tiếp.
- Hiển thị lịch sử quét và danh sách tên miền được phát hiện.
- Hỗ trợ lọc tên miền theo mức độ rủi ro.
- Cung cấp trang chi tiết với ảnh chụp website và các chỉ số phân tích.
- Cho phép tải báo cáo JSON, CSV và HTML.
- Hỗ trợ người phân tích xác nhận và gán nhãn các tên miền nghi ngờ là phishing.

### 2.9. Đánh giá thực nghiệm
- Xây dựng bộ dữ liệu website phục vụ kiểm thử.
- Hỗ trợ đánh giá trên dữ liệu offline bằng Playwright mà không cần truy cập mạng bên ngoài.
- Tính toán các chỉ số đánh giá và so sánh hiệu quả giữa các thành phần.
- Thực hiện thử nghiệm loại bỏ từng thành phần để đánh giá mức độ đóng góp của từng nhóm đặc trưng.
- Đo lường thời gian thực thi và mức độ bao phủ của quá trình sinh tên miền.

### 2.10. Quản lý vận hành
- Kiểm tra cấu hình trước khi thực thi.
- Hỗ trợ điều chỉnh số lượng tác vụ xử lý đồng thời và kích thước lô dữ liệu.
- Theo dõi hiệu năng và mức sử dụng tài nguyên.
- Hỗ trợ tiếp tục phiên quét, dọn dẹp dữ liệu và quản lý dung lượng lưu trữ.
- Bảo vệ các phiên quét đang hoạt động khi thực hiện thao tác xóa dữ liệu.

## 3. Kết quả đạt được

BrandGuard đã hoàn thiện hệ thống phát hiện và đánh giá nguy cơ giả mạo thương hiệu với quy trình xử lý xuyên suốt từ sinh tên miền, kiểm tra hạ tầng, thu thập dữ liệu đến phân tích và tổng hợp kết quả.

Hệ thống cung cấp cả giao diện dòng lệnh và giao diện Web, hỗ trợ lưu trữ lịch sử, xuất báo cáo và đánh giá thực nghiệm trên bộ dữ liệu kiểm thử. Các kết quả được trình bày kèm bằng chứng cụ thể, giúp người phân tích có cơ sở để xác minh và đưa ra nhận định về những tên miền có nguy cơ giả mạo thương hiệu.