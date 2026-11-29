# Ghi nhận thư viện và thiết kế

Không phát hành lại dependency directories hoặc binary thư viện trong source/runtime zip. Cài từ registry/nguồn được ghim; frontend bundle chứa mã thư viện theo giấy phép tương ứng, các license comments được công cụ build giữ khi có.

React, Vite, Tailwind CSS, React Router, TanStack Query, Recharts và TypeScript có giấy phép nguồn mở trong metadata packages đã khóa; lucide-react icons theo ISC. Đối chiếu giấy phép cụ thể tại repository liên kết trong package metadata trước khi phân phối rộng hơn phạm vi đồ án. getdesign CLI/template nguồn ở https://github.com/VoltAgent/awesome-design-md (MIT). Không dùng logo/nội dung thương mại mydealz.

Font dùng Segoe UI/system-ui/Arial từ hệ điều hành, không đóng gói font Averta hoặc tải font bên ngoài. Không cần quyền font thương mại bổ sung để nhúng tài nguyên vì không có font file được phát hành.

PE Insight Lab gọi các lớp từ nguồn thrember chính thức đã cài; không copy các mẫu/dataset/pretrained models từ repository liên quan. Xem nguồn và quyết định adapter ở schema.md. Tài liệu phương pháp viết lại bằng tiếng Việt, có nguồn tham khảo.
