# Nguồn thiết kế và áp dụng

Đã chạy `npx.cmd --yes getdesign@latest add mydealz` từ gốc dự án. Registry bị chặn kết nối (EACCES). Thử offline npx không tìm được metadata; sau đó chạy CLI getdesign **0.6.26** đã cài trong cache npm, lệnh `add mydealz` tạo `DESIGN.md` tại project root. Đã đọc tệp thực tế trước khi viết UI. Không tuyên bố lấy được bản latest qua mạng.

Nguồn chính thức để đối chiếu: https://getdesign.md/mydealz/design-md và https://www.npmjs.com/package/getdesign.

Áp dụng:

| Token DESIGN.md | Sản phẩm |
|---|---|
| canvas #f3f5f7, surface #ffffff | Nền xám mát, thẻ trắng mật độ cao |
| primary #30a83c, green-strong #197e25 | Điểm nhấn xanh; nút chữ nhỏ dùng green-strong để tăng tương phản |
| hairline #dfe1e4, radius 8px | Cards, bảng và các panel |
| full 540px | Nút, search và trạng thái pill |
| cold #034eb1, hot #ce1736 | SHAP giảm/tăng raw margin, luôn kèm chữ/giá trị |
| spacing 4/8/12/16/24/40 | Padding và khoảng cách có trật tự |
| two weights 500/700 | System font hỗ trợ tiếng Việt; không nhúng Averta có bản quyền |
| feed + right sidebar, breakpoint 768px | Danh sách kết quả + trạng thái; xếp một cột khi hẹp |

Header có brand riêng PE Insight Lab, tìm lịch sử và trạng thái backend. Thẻ kết quả dùng tên/hash/kích thước/model/thời điểm/trạng thái và link chi tiết. Không copy logo, nội dung mua sắm, mascot hoặc bỏ phiếu. Không đổi thành giao diện neon cybersecurity.

Focus bàn phím có outline, trạng thái có nhãn chữ, responsive laptop/mobile, giảm chuyển động theo prefers-reduced-motion. Font hệ thống và icons lucide-react được bundle offline. Giao diện kiểm tra bằng TypeScript/build và component tests; browser automation không có surface được kết nối trong phiên này nên chưa xác nhận bằng screenshot trực quan.
