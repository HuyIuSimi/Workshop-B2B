# ServiceDesk: Cổng hỗ trợ IT B2B trên AWS

> Trạng thái: mã nguồn và kiểm thử local đã có. Các bước AWS dưới đây là hướng dẫn cần chạy và xác minh; chưa có production URL hoặc ảnh triển khai thật. Xem [sổ minh chứng](EVIDENCE.md).

## Mục lục

1. [Bài toán và phạm vi](#1-bài-toán-và-phạm-vi)
2. [Kiến trúc và dữ liệu](#2-kiến-trúc-và-dữ-liệu)
3. [Điều kiện tiên quyết](#3-điều-kiện-tiên-quyết)
4. [Cài đặt và kiểm thử local](#4-cài-đặt-và-kiểm-thử-local)
5. [Triển khai AWS](#5-triển-khai-aws)
6. [Tạo tài khoản và sử dụng](#6-tạo-tài-khoản-và-sử-dụng)
7. [Kiểm thử nghiệm thu](#7-kiểm-thử-nghiệm-thu)
8. [Vận hành và khôi phục](#8-vận-hành-và-khôi-phục)
9. [Chi phí](#9-chi-phí)
10. [Dọn dẹp](#10-dọn-dẹp)

## 1. Bài toán và phạm vi

Một công ty hỗ trợ IT phục vụ nhiều khách hàng doanh nghiệp. Khi yêu cầu đến từ điện thoại và tin nhắn rời rạc, hai bên khó theo dõi ai đã tiếp nhận, đã trao đổi gì và khi nào hoàn thành.

ServiceDesk cho phép khách hàng tạo ticket, theo dõi trạng thái và phản hồi. Nhân viên nhà cung cấp xem các ticket, trao đổi và chuyển trạng thái. Dữ liệu của hai doanh nghiệp được tách ở backend. Một website HTTPS là minh chứng sản phẩm; không cần video bổ sung nếu link và tài khoản thử hoạt động.

Phạm vi một ngày: đăng nhập, danh sách phân trang, tạo ticket, chi tiết, phản hồi, lịch sử và ba trạng thái `NEW → IN_PROGRESS → RESOLVED`. Hai doanh nghiệp mẫu và một nhân viên. Không đăng ký tự do, upload file, email, SMS, AI, thanh toán hoặc realtime.

Tiêu chí thành công: hoàn thành luồng khách hàng → nhân viên → khách hàng trên production; refresh vẫn còn dữ liệu; khách hàng B không truy cập ticket A; retry tạo ticket không trùng; có log, COST và hướng dẫn clean-up. Không gọi bản chỉ chạy local là production.

## 2. Kiến trúc và dữ liệu

Amplify Hosting phục vụ frontend React tĩnh. Cognito xác thực bằng SRP, cấp access token. HTTP API kiểm tra JWT và scope, Lambda tra hồ sơ người dùng để quyết định công ty và vai trò. Lambda đọc/ghi DynamoDB. CloudWatch giữ log Lambda và access log của HTTP API trong 14 ngày; bốn alarm (API `5xx`, lỗi Lambda, Lambda bị throttle, DynamoDB bị throttle) gửi thông báo tới Amazon SNS topic để email cho người vận hành. Lambda gửi trace AWS X-Ray, một CloudWatch dashboard hiển thị sức khỏe hệ thống trên một màn hình, và AWS Budgets gửi email trước khi chi phí vượt ngân sách tháng.

Chọn Lambda/HTTP API/DynamoDB On-demand vì tải nhỏ, không đều và không cần quản trị máy chủ. Cognito tránh tự xây hệ thống mật khẩu. Không có VPC/NAT vì ứng dụng không truy cập tài nguyên riêng trong VPC. Tách biệt dữ liệu dựa trên IAM và kiểm tra quyền trong backend, không dựa trên CORS.

| Item | Khóa | Mục đích |
|---|---|---|
| Profile | `USER#sub / PROFILE` | Vai trò và công ty do quản trị viên cấp |
| Ticket | `TICKET#id / META` | Nội dung, trạng thái và version |
| Event | `TICKET#id / EVENT#time#uuid` | Phản hồi hoặc thay đổi trạng thái |
| Idempotency | `USER#sub / IDEMP#key` | Chống tạo trùng; TTL tối thiểu dự kiến bảy ngày |

`CompanyIndex` truy vấn theo công ty; `StaffIndex` phục vụ nhân viên xem toàn bộ ticket. GSI cập nhật eventual consistency, vì vậy ticket mới có thể xuất hiện chậm trong danh sách; chi tiết dùng consistent read. TTL xóa bất đồng bộ, marker có thể tồn tại lâu hơn bảy ngày.

### Cập nhật realtime (không cần F5)

Khi khách hàng hoặc nhân viên tạo ticket, phản hồi hay đổi trạng thái, bên kia thấy thay đổi trong khoảng 1–2 giây:

1. Trình duyệt mở **API Gateway WebSocket API** (`wss://…/live?token=<access token>`). Lambda `servicedesk-workshop-ws` làm **REQUEST authorizer**: kiểm `iss`/`client_id`/`token_use`, nhờ Cognito `GetUser` xác minh chữ ký, hạn và thu hồi, rồi đọc hồ sơ để xác định phạm vi `STAFF` hoặc `COMPANY#<id>`.
2. `$connect` lưu item `WSCONN#<phạm vi> / CONN#<connectionId>` (TTL ~2 giờ); `$disconnect` xóa item.
3. Mỗi lần ghi ticket, **DynamoDB Streams** đẩy bản ghi tới Lambda `servicedesk-workshop-notify` (bộ lọc chỉ nhận `TICKET#`).
4. Notifier gửi `{type, ticketId, kind}` tới kết nối của **đúng công ty sở hữu** và nhân viên; kết nối đã chết (410) bị xóa.
5. Trình duyệt nhận tin rồi gọi lại REST API đã xác thực. Tin push không chứa dữ liệu ticket, nên phân quyền vẫn nằm duy nhất ở backend.

Lựa chọn: WebSocket + Streams vì đẩy ngay, không polling, tách khỏi đường xử lý API. Token đi qua query string (trình duyệt không cho đặt header cho WebSocket) nên stage WebSocket **tắt execution log/data trace**; Lambda ghi log có cấu trúc không chứa token. Kết nối sống tối đa 2 giờ; client tự kết nối lại sau 50 phút và sau khi rớt mạng (backoff tối đa 30 giây). Không kiểm header `Origin` vì token nằm trong `sessionStorage`, không phải cookie, nên trang lạ không thể tự mở kết nối thay người dùng.

| Item | Khóa | Mục đích |
|---|---|---|
| Kết nối realtime | `WSCONN#STAFF` hoặc `WSCONN#COMPANY#id / CONN#connectionId` | Danh sách kết nối cần đẩy tin; TTL dọn kết nối sót |

Tự vẽ diagram theo [hướng dẫn kiến trúc](architecture-guide.md). Không nộp sơ đồ AI như thể bạn tự vẽ.

## 3. Điều kiện tiên quyết

- Tài khoản AWS có billing đang hoạt động; region: selected Region của project (bản demo này dùng `ap-southeast-2`; xem AWS Settings > View all projects > Overview > Additional Info > Region).
- Node.js 22+ tương thích Vite, npm, Python 3.11+, Git; bộ cài dependency yêu cầu Internet.
- AWS CLI v2 để đăng nhập SSO; Python deployment sử dụng credential chain của boto3.
- Danh tính deploy cần quyền quản lý CloudFormation, S3 artifact, Amplify, Cognito, Lambda, HTTP API, DynamoDB, CloudWatch Logs/Alarms/Dashboards, SNS, AWS Budgets (`budgets:ModifyBudget`, `budgets:ViewBudget`), access log của HTTP API (`logs:CreateLogDelivery`, `logs:PutResourcePolicy`, `logs:DescribeResourcePolicies`, `logs:DescribeLogGroups`) và tạo/truyền IAM execution role cho Lambda.
- Một hộp thư bạn đọc được trong lúc làm workshop; nơi nhận email xác nhận đăng ký alarm và cảnh báo ngân sách.
- Quyền deploy và quyền runtime là hai phạm vi riêng. Lambda chỉ có quyền cần thiết với bảng/index/log của ứng dụng. Tổ chức nên cấp deployment role theo chính sách nội bộ; không gắn AdministratorAccess cho Lambda.
- Không dùng root access key; không gửi credential trong chat hoặc commit `.aws`, `.env`, `.local`.

Đăng nhập nếu tổ chức có IAM Identity Center:

```powershell
aws configure sso --profile workshop
aws sso login --profile workshop
aws sts get-caller-identity --profile workshop
```

Nếu không có SSO, sử dụng cơ chế CLI được tổ chức cho phép; đừng tự đoán SSO start URL. Bản CLI portable đã chuẩn bị riêng trong máy hiện tại có thể chạy qua `D:\Workshop2\.local\aws-cli\Amazon\AWSCLIV2\aws.exe`; thư mục này không được đưa vào repo.

## 4. Cài đặt và kiểm thử local

Trong thư mục repository:

```powershell
npm ci
python -m pip install -r requirements.txt
python -m pytest -q
npm run build
python infra/template.py
```

Kết quả kỳ vọng: test thành công, frontend tạo thư mục `dist`, generator tạo `infra/template.json`. Bộ test dùng Moto để mô phỏng DynamoDB; kết quả không thay thế kiểm thử AWS thật.

```powershell
npm run dev
```

Trang local hiển thị login; khi chưa có cấu hình AWS, nút đăng nhập bị vô hiệu hóa có giải thích. Không có chế độ login giả. Nếu cần gọi backend thật từ local, điền cấu hình theo `.env.example`, thêm đúng origin local vào CORS template và redeploy; mặc định chỉ production origin được phép.

## 5. Triển khai AWS

Kiểm tra danh tính trước khi tạo tài nguyên:

```powershell
python scripts/deploy.py --profile workshop --phase identity
```

Đối chiếu account/role với tài khoản dự định dùng. Sau đó:

```powershell
python scripts/deploy.py --profile workshop --phase all --alert-email you@example.com
```

Thay `you@example.com` bằng hộp thư của bạn. Địa chỉ là tham số của stack, không ghi cứng trong code. Tùy chọn: `--budget-usd 10` đổi ngân sách tháng (mặc định 5).

**Xác nhận đăng ký cảnh báo.** Vài phút sau AWS gửi email *AWS Notification - Subscription Confirmation*. Bấm **Confirm subscription**; nếu chưa xác nhận, alarm sẽ không gửi được email. Trong SNS Console, subscription của topic `servicedesk-workshop-alerts` phải ở trạng thái *Confirmed*.

Script đóng gói Lambda, upload vào bucket artifact riêng tư, validate template, tạo/cập nhật CloudFormation, build frontend với cấu hình public từ stack output, upload gói tĩnh vào Amplify và chờ trạng thái `SUCCEED`. Stack name mặc định `servicedesk-workshop`; profile/region có thể truyền bằng tham số.

Thông tin non-secret được ghi vào `.local/deployment.json`; mật khẩu và token không được ghi. Source cloud infrastructure là `infra/template.py`, JSON sinh ra để review. Bucket artifact được script tạo ngoài stack. Dừng script giữa chừng không nhất thiết hủy deployment; kiểm tra trạng thái và chạy lại cùng stack để tiếp tục.

Để triển khai riêng từng phần:

```powershell
python scripts/deploy.py --profile workshop --phase infra --alert-email you@example.com
python scripts/deploy.py --profile workshop --phase hosting
```

Mở CloudFormation → stack → Resources/Outputs, chụp ảnh trạng thái thành công. Mở URL `WebsiteUrl` do script in ra. Không tự ghép URL rồi tuyên bố đã hoạt động. CORS được template tham chiếu đúng domain Amplify; cấu hình SPA rewrite hỗ trợ đường dẫn `/tickets/{id}`.

## 6. Tạo tài khoản và sử dụng

```powershell
python scripts/seed.py --profile workshop
```

Script hỏi mật khẩu riêng tư từng tài khoản; dùng tối thiểu 12 ký tự gồm chữ hoa/thường, số và ký tự đặc biệt. Ghi nhớ hoặc lưu bằng password manager riêng. Script chạy lại sẽ đặt lại mật khẩu của ba tài khoản này.

| Username | Công ty | Vai trò |
|---|---|---|
| `customer-a` | Lotus Studio | CUSTOMER |
| `customer-b` | River Logistics | CUSTOMER |
| `support-agent` | ServiceDesk | STAFF |

Đăng nhập customer-a, tạo ticket “Máy in tầng 2 không kết nối”, danh mục Máy in, mô tả bằng dữ liệu giả. Ghi lại ID ticket. Đăng xuất, dùng support-agent để phản hồi “Đã tiếp nhận, đang kiểm tra kết nối” và chuyển sang Đang xử lý. Quay lại customer-a, refresh và kiểm tra tiến độ. Cuối cùng staff đánh dấu Hoàn thành.

Tài khoản staff có thể thao tác ticket của cả hai công ty. Chỉ chia sẻ thông tin thử với người chấm qua kênh riêng; không đưa mật khẩu vào website công khai hoặc README. Cấp tài khoản mới nếu cần thêm người thử; không coi ba tài khoản dùng chung là thiết kế định danh cho doanh nghiệp thật.

## 7. Kiểm thử nghiệm thu

Chạy [script kiểm thử production](../scripts/smoke.mjs) sau khi seed; nhập mật khẩu trong terminal riêng:

```powershell
node scripts/smoke.mjs
```

Script tạo ticket dữ liệu giả và giữ chúng để phục vụ minh chứng; không chạy trên dữ liệu khách hàng thật. Kiểm tra thêm trên browser:

1. Truy cập link HTTPS, đăng nhập đúng/sai.
2. Tạo ticket, đóng/mở trang và kiểm tra dữ liệu còn tồn tại.
3. Nhân viên phản hồi/chuyển trạng thái; khách hàng xem lại.
4. Đăng nhập customer-b và truy cập URL ticket A: phải báo không tìm thấy; không lộ nội dung.
5. Gọi API không token: phải 401; customer gọi PATCH status: 403.
6. Gửi lại POST với cùng Idempotency-Key và payload: cùng ticket ID. Đổi payload nhưng giữ key: 409.
7. Gửi tiêu đề trống: 400. Giả companyId/role trong body không đổi được quyền.
8. Mở trực tiếp đường dẫn chi tiết trong tab mới: không bị lỗi hosting 404.
9. Kiểm tra màn hình điện thoại, các trạng thái loading/empty/error.
10. Kiểm tra đường gửi cảnh báo: chuyển một alarm sang ALARM, xác nhận email đến, rồi alarm tự về OK ở lần đánh giá kế tiếp:

```powershell
aws cloudwatch set-alarm-state --profile workshop --region ap-southeast-2 --alarm-name servicedesk-workshop-5xx --state-value ALARM --state-reason "Workshop notification test"
```

11. Kiểm thử realtime tự động (cần `.local/demo-accounts.json` từ `seed.py --generate` hoặc nhập mật khẩu):

```powershell
node scripts/smoke_realtime.mjs
```

Script mở 3 WebSocket (customer-a, customer-b, support-agent), kiểm: không token / token rác / ID token bị từ chối; staff nhận tin ticket mới; customer-a nhận tin khi nhân viên phản hồi và đổi trạng thái; tin chỉ có `type`, `ticketId`, `kind`; **customer-b không nhận gì**. Kiểm thêm bằng 2 trình duyệt: badge “Trực tiếp” trên thanh tiêu đề, DevTools > Network > WS trả `101`; khi chụp ảnh phải che token trong URL.

12. Sau smoke test, mở dashboard `servicedesk-workshop-ops` (output `DashboardUrl` của stack) và chụp số request, độ trễ, capacity DynamoDB. Trong X-Ray (CloudWatch > Traces) mở một trace và chỉ ra segment Lambda và DynamoDB.

Lấy token chỉ trong công cụ kiểm thử riêng; không chụp hoặc paste token vào tài liệu. UI giới hạn nội dung nhưng server vẫn kiểm tra lại. Search áp dụng trên danh sách đã tải, nhãn ghi rõ; bộ lọc trạng thái đọc tiếp (tối đa năm trang DynamoDB mỗi request) cho đến khi đủ trang, nên không trả trang rỗng khi vẫn còn kết quả khớp; nút Tải thêm tiếp tục từ cursor.

## 8. Vận hành và khôi phục

CloudWatch → Logs → `/aws/lambda/servicedesk-workshop-api`: tìm theo request ID. Log gồm route, status và latency, không chứa nội dung ticket hoặc token. Access log của API trong `/aws/apigateway/servicedesk-workshop-http` ghi request ID, route, status, latency, lỗi integration/authorizer và user sub, không ghi body hay token. Bảy alarm (`-5xx`, `-errors`, `-throttles`, `-dynamodb-throttles`, cùng `-ws-errors`, `-notify-errors`, `-notify-iterator-age` của realtime) gửi cả trạng thái ALARM và OK tới SNS topic qua email. Log realtime: `/aws/lambda/servicedesk-workshop-ws` (`ws.authorize` allow/deny kèm mã lý do, `ws.connect`, `ws.disconnect`) và `/aws/lambda/servicedesk-workshop-notify` (`ws.notify` với số tin gửi/kết nối đã chết). Nếu realtime chậm: xem `IteratorAge` trên dashboard; nếu mất tin, người dùng vẫn thấy dữ liệu đúng khi kết nối lại (client tự gọi lại REST). Khi điều tra: bắt đầu từ dashboard, lấy request ID tra access log và log Lambda, rồi xem trace X-Ray. Không có cảnh báo SMS hoặc Slack.

API throttle mặc định 5 request/giây, burst 10. Script đặt Lambda reserved concurrency 5 chỉ khi tài khoản đủ quota để vẫn giữ 100 concurrency chưa dự trữ; nếu không, ghi rõ không áp dụng reservation. Các giới hạn này không phải spending cap.

Lỗi DynamoDB được chuyển thành 503 an toàn. Retry tạo ticket sử dụng cùng key khi payload không đổi. Trạng thái và event được ghi cùng transaction, version cũ trả 409. Với comment, lỗi mạng mơ hồ có thể đã ghi thành công: tải lại trước khi gửi lần nữa vì comment chưa có idempotency.

PITR được bật. Khi cần phục hồi: chọn thời điểm hợp lệ trong DynamoDB Backups, restore sang bảng mới, chờ ACTIVE, kiểm tra dữ liệu/index, lập phương án chuyển Lambda và IAM sang bảng mới rồi cập nhật IaC để tránh drift. Không xóa bảng cũ trước khi kiểm chứng. Đây là runbook, chưa có restore drill hoặc RTO/RPO đã đo. Không có DR đa region.

## 9. Chi phí

Đọc [COST](COST.md), chạy `python scripts/cost_estimate.py`. Ước lượng có dự phòng khoảng $0.38 cho một ngày thử hoặc $4.38 cho tháng tải nhỏ, trước Free Tier (trong đó $3.00 là CloudWatch dashboard; nếu tài khoản còn free tier của CloudWatch thì cả tháng khoảng $1.38; realtime push chiếm khoảng $0.36, chủ yếu là 3 alarm); đây là giả định, không phải billing thực tế. Mục tiêu ngân sách $1–3 có khoảng dự phòng. Hoàn thiện AWS Pricing Calculator và ảnh dự toán trước nộp bài.

Không có VM chạy thường trực, NAT hoặc dịch vụ SMS. Cần tính cả hai GSI, transaction, PITR, hosting transfer, log, bốn alarm, dashboard và X-Ray. AWS Budgets trong stack gửi email khi chi phí thực tế đạt 80% và dự báo đạt 100% ngân sách tháng; budget chỉ cảnh báo, không chặn chi tiêu. Xóa app sau chấm bài; ngừng truy cập không tự xóa tài nguyên.

## 10. Dọn dẹp

Chỉ thực hiện sau khi người chấm không còn cần link. Xóa stack sẽ xóa app, user pool và dữ liệu demo.

```powershell
python scripts/cleanup.py --profile workshop
```

Lệnh đầu chỉ liệt kê tài nguyên trong phạm vi cần xóa. Kiểm tra account, stack, Amplify app, bảng và bucket. Khi đã chắc chắn:

```powershell
python scripts/cleanup.py --profile workshop --execute --confirm-stack servicedesk-workshop
```

Script xóa stack trước (gồm SNS topic, alarm, dashboard, budget và hai log group), chờ hoàn tất rồi chỉ empty/delete bucket artifact được ghi trong deployment metadata và có tag khớp. Không xóa tài nguyên dùng chung. Kiểm tra thủ công backup/bảng restore đã tạo ngoài stack, cấu hình thêm thủ công và các tài nguyên retained nếu bạn sửa template. Sau đó kiểm tra Billing theo dịch vụ; số liệu có thể cập nhật trễ.

## Minh chứng cần hoàn thiện

Theo [EVIDENCE](EVIDENCE.md), chụp màn hình thật từng bước, che secret, bổ sung sơ đồ tự vẽ và link production đã thử. Các phần này chưa thể thay bằng ảnh mock hoặc xác nhận dựa riêng vào test local.
