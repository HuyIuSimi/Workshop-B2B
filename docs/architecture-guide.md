# Student-owned architecture / Kiến trúc do sinh viên tự vẽ

The final diagram must be drawn and explained by the student. This guide is not the final architecture submission. / Sơ đồ cuối phải do bạn tự vẽ và giải thích; tài liệu này chỉ hướng dẫn.

## Draw / Cách vẽ

1. Open draw.io and enable the AWS shape library. Obtain current official icons from [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/).
2. Put two actor icons on the left: customer company and service staff.
3. Put AWS Amplify Hosting above the main request path; label “Static React app / HTTPS”. Amplify is managed hosting; do not draw it inside a private subnet.
4. Put Amazon Cognito beside the browser-to-auth flow. Label “SRP login → access token”.
5. Draw the main path left-to-right: browser → Amazon API Gateway (HTTP API + JWT authorizer) → AWS Lambda → Amazon DynamoDB.
6. Put Amazon CloudWatch below Lambda/API. Use a dashed monitoring line for logs/metrics (Lambda logs, API access logs, dashboard). Label alarms “API 5xx, Lambda errors/throttles, DynamoDB throttles ≥ 1 / 1 minute”. Draw CloudWatch → Amazon SNS → email (operator). Put AWS X-Ray beside Lambda with a dashed trace line.
6b. Put AWS Budgets near the account boundary with an arrow to the same email; label “80% actual / 100% forecast”. It watches account cost, not the request path.
7. Put AWS IAM beside Lambda as an execution role relationship, not a hop through which every business request flows.
8. Draw the AWS account/region boundary around regional resources. Do not imply all AWS-managed endpoints belong to your VPC. This MVP creates no VPC.
9. Put AWS CloudFormation and a private S3 code-artifact bucket in a separate “Deployment” area. They are not part of the user request path.
9b. Realtime push: add a second **Amazon API Gateway** icon labelled “WebSocket API ($connect authorizer)” between the browser and two new **AWS Lambda** icons: “ws (authorizer / connect)” and “notify”. Draw **Amazon DynamoDB Streams** from the table to “notify” (label “TICKET# changes, filtered”), then a dashed arrow “PostToConnection {type, ticketId, kind}” from “notify” back through the WebSocket API to the browser. Draw “ws” → Cognito (“GetUser verifies token”) and “ws” → DynamoDB (“profile, WSCONN# items”). Number the realtime steps separately from the request path.
10. Use consistent spacing and arrow directions. Export an editable `.drawio` and a clear PNG/SVG; place them in `docs/images/` after drawing.

Trong draw.io, xếp người dùng bên trái; Cognito cạnh luồng đăng nhập; HTTP API → Lambda → DynamoDB theo chiều ngang. Amplify phục vụ frontend; CloudWatch nhận log/metric; IAM biểu diễn quyền, không phải bước truyền dữ liệu. S3 chỉ giữ gói triển khai Lambda. Ghi đúng ranh giới AWS/region, không vẽ subnet không tồn tại. Xuất file chỉnh sửa được và ảnh rõ nét sau khi tự hoàn thiện.

## Explain / Giải thích

| Question / Câu hỏi | Answer / Trả lời |
|---|---|
| Why serverless? / Vì sao serverless? | Low and irregular workshop traffic; no VM maintenance or idle server charge. / Tải nhỏ, không đều; không vận hành máy chủ thường trực. |
| Does JWT identify the tenant? / JWT quyết định công ty? | JWT supplies a verified user sub. Lambda reads a server-controlled profile to determine company and role. / Lambda dùng sub tra hồ sơ tin cậy, không tin companyId phía client. |
| Why two indexes? / Vì sao hai GSI? | CompanyIndex lists one company's tickets; StaffIndex lists provider-wide tickets. No whole-table Scan in business routes. / Hai kiểu truy cập được Query theo khóa riêng. |
| Why can a fresh ticket be briefly absent from a list? | GSI is eventually consistent; ticket detail uses a strongly consistent table read. / Refresh danh sách sau khi GSI cập nhật. |
| How do retries avoid duplicates? | Creation uses an idempotency marker and ticket in one transaction; same key with different content returns 409. / Không ghi một phần marker hoặc ticket. |
| How is a concurrent status update handled? | A version condition and history write share one transaction. / Ghi trạng thái và lịch sử cùng transaction, xung đột trả 409. |
| What happens if the database is unavailable? | Safe 503 message, retry UI, structured logs, alarms email the operator via SNS. / Không báo thành công giả; người dùng thử lại; alarm gửi email qua SNS. |
| How do you know something is wrong? / Làm sao biết hệ thống lỗi? | 4 alarms (API 5xx, Lambda errors, Lambda throttles, DynamoDB throttles) → SNS email; dashboard for overview; request ID links access log, Lambda log and X-Ray trace. / Alarm → email; dashboard; tra request ID qua access log, log Lambda, trace X-Ray. |
| Why is the SNS topic not KMS-encrypted? / Vì sao SNS không mã hóa KMS? | CloudWatch alarms cannot publish to a topic using the AWS managed `aws/sns` key; a customer managed key costs $1/month. Messages carry only alarm metadata, and the topic policy allows only CloudWatch from this account over TLS. / Alarm không publish được vào topic dùng khóa `aws/sns`; nội dung chỉ là metadata alarm. |
| How does realtime push work? / Realtime hoạt động thế nào? | Ticket writes → DynamoDB Streams → notifier Lambda → WebSocket frames to the owning company's and staff connections. Frames carry only `{type, ticketId, kind}`; the browser re-reads via REST, so authorization stays in `ticket_for()`. / Ghi ticket → Streams → Lambda notify → đẩy gợi ý qua WebSocket; client gọi lại REST nên phân quyền không đổi. |
| How is the WebSocket authenticated? / Xác thực WebSocket? | A REQUEST authorizer checks issuer, app client and token use, then Cognito `GetUser` verifies the access token (signature, expiry, revocation). Stage logging is off because the token is in the query string. / Authorizer kiểm issuer, client, loại token rồi Cognito xác minh; tắt log stage vì token nằm ở query string. |
| Why not polling? / Vì sao không polling? | Polling costs a request + Lambda + DynamoDB read every few seconds per open tab and still lags; push costs connection minutes only and updates within ~1–2 s. / Polling tốn request liên tục và vẫn trễ; push chỉ tính phút kết nối. |
| How is cost controlled? / Kiểm soát chi phí? | Pay-per-request services, API throttling, AWS Budgets email at 80%/100%, 14-day logs, cleanup script. Budgets alert, they do not cap. / Budgets chỉ cảnh báo, không chặn chi tiêu. |
| What recovery exists? | IaC recreates infrastructure; PITR is enabled for data recovery. Restoring creates a new table and requires deliberate cutover. / Không tự phục hồi dữ liệu bằng cách chỉ deploy lại stack. |
| Why no private subnet? | Lambda only calls AWS-managed services; no private database or VPC resource is required. IAM and authentication protect data access. / Không thêm NAT/VPC chỉ để có nhiều dịch vụ. |
| Is this enterprise-ready? | No: manual onboarding, one region, no tested recovery objectives, limited abuse controls. / Đây là MVP workshop với giới hạn công khai. |

## Presentation outline / Dàn ý trình bày 90 giây

Describe the customer problem → explain login and tenant boundary → follow a create request → explain persistence and staff response → describe failure, cost and cleanup.

Nêu khó khăn khi gửi yêu cầu qua nhiều kênh → giải thích đăng nhập và tách dữ liệu công ty → đi theo một request tạo ticket → phản hồi/cập nhật trạng thái → nói về lỗi, chi phí và clean-up.
