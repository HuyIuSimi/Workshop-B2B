## Tổng quan project, đây là một workshop cần demo. 
Tiêu chuẩn cho Workshop
Dưới đây là Khung tiêu chuẩn Best Practices giúp sinh viên định hướng, rà soát và xây dựng Workshop đạt chất lượng cao nhất theo đúng chuẩn mực của AWS và chương trình FCAJ.
Ý tưởng & Mục tiêu bài toán (Problem Statement & Scope) (→ hcm-rules.awsfcaj.com)

Bối cảnh & Bài toán thực tế:
Hệ thống được xây dựng nhằm giải quyết vấn đề gì trong thực tế?
Đối tượng sử dụng / khách hàng mục tiêu là ai?
Ví dụ: Hệ thống thu thập và giám sát dữ liệu IoT thời gian thực, Pipeline xử lý dữ liệu tự động, Hệ thống logging & alert tập trung cho Microservices,…
Mục tiêu cụ thể & Tiêu chí hoàn thành:
Đầu ra mong muốn rõ ràng: Dashboard trực quan, RESTful API hoạt động, hệ thống cảnh báo tự động gửi email/Slack khi có sự cố,…
Tiêu chí đo lường sự thành công của giải pháp.
Phù hợp định hướng Cloud & AWS:
Đề tài gắn liền với hệ sinh thái AWS, tập trung khai thác các dịch vụ Cloud hiện đại, tránh đề tài lệch chủ đề hoặc mang tính chất lý thuyết đơn thuần.

Kiến trúc & Thiết kế kỹ thuật (Architecture & Well-Architected Best Practices) (→ hcm-rules.awsfcaj.com)

Sơ đồ kiến trúc (Architecture Diagram):
Sơ đồ trực quan, thẩm mỹ, vẽ bằng các công cụ chuyên nghiệp (draw.io, Excalidraw, Lucidchart, Figma,…).
Sử dụng bộ icon chính thức của AWS (AWS Architecture Icons mới nhất), ghi đúng tên dịch vụ và thể hiện rõ luồng dữ liệu giữa các thành phần.
Lưu ý quan trọng: Sinh viên phải tự tay thiết kế và hiểu cặn kẽ kiến trúc của mình. Không sử dụng sơ đồ do GenAI tạo 100% (xem quy tắc khóa điểm tại Proposal / Workshop (→ hcm-rules.awsfcaj.com)).
Lựa chọn dịch vụ:
Giải thích rõ căn cứ lựa chọn các dịch vụ (S3, Lambda, API Gateway, DynamoDB, SQS, ECS,…): dựa trên tiêu chí chi phí, tính sẵn sàng cao (High Availability), mô hình Serverless hay Managed Services.
Bảo mật & Quản lý danh tính (Security Pillar - Tiêu chí trọng tâm):
Thiết lập IAM Role, IAM Policy tuân thủ nghiêm ngặt nguyên tắc Least Privilege (quyền tối thiểu cần thiết).
Hạn chế tối đa public tài nguyên ra Internet (đặt tài nguyên trong Private Subnet, sử dụng VPC Endpoint, cấu hình Security Group chặt chẽ).
Tuyệt đối không hard-code credentials (Access Key, Secret Key, token, mật khẩu cơ sở dữ liệu) trong code, file cấu hình hoặc GitHub repository.
Độ tin cậy & Vận hành (Reliability & Operational Excellence):
Thiết kế có tính chịu lỗi, khả năng mở rộng (Auto Scaling, kiến trúc hướng sự kiện Event-driven, hàng đợi SQS giải phóng tải).
Thiết lập cơ chế giám sát, logging và cảnh báo tự động (CloudWatch Logs, Metrics, Alarms).

Dự toán & Tối ưu chi phí (Cost Estimation & Optimization) (→ hcm-rules.awsfcaj.com)
BẮT BUỘC: Theo tiêu chí chấm Workshop, báo cáo hoặc bài trình bày thiếu phần COST sẽ nhận 0 điểm mục Trình bày.

Bảng dự toán chi phí (Cost Estimation):
Xây dựng bảng dự toán chi phí chi tiết bằng công cụ AWS Pricing Calculator (→ calculator.aws).
Dự toán dựa trên kịch bản tải thực tế (lưu lượng request, dung lượng lưu trữ, băng thông mạng).
Chiến lược tối ưu chi phí (Cost Optimization):
Đề xuất các phương án tối ưu: tận dụng AWS Free Tier, ưu tiên kiến trúc Serverless trả tiền theo lượt sử dụng, thiết lập vòng đời dữ liệu (S3 Lifecycle Policy), lựa chọn dung lượng và compute tier phù hợp.
Quy trình dọn dẹp tài nguyên (Clean-up):
Cung cấp các bước hướng dẫn dọn dẹp chi tiết sau khi thực hành xong (xóa stack, empty và xóa S3 bucket, tắt alarm, giải phóng Elastic IP…) để tránh phát sinh chi phí ngoài ý muốn trên tài khoản AWS.

Hướng dẫn thực hành Step-by-Step & Demo sản phẩm (→ hcm-rules.awsfcaj.com)

Điều kiện tiên quyết (Prerequisites):
Nêu rõ các yêu cầu trước khi thực hành: tài khoản AWS, Region khuyến nghị, quyền IAM cần thiết.
Các công cụ cần cài đặt và cấu hình: AWS CLI, Git, Docker, SAM, CDK hoặc Terraform (nếu áp dụng).
Hướng dẫn từng bước chi tiết (Step-by-step Lab Guide):
Phân chia thành từng bước rõ ràng, logic (Step 1: Khởi tạo mạng VPC -> Step 2: Cấu hình IAM Role -> Step 3: Triển khai backend -> …).
Cung cấp đầy đủ câu lệnh CLI, cấu hình file mẫu, screenshot hướng dẫn trực quan trên AWS Management Console.
Đảm bảo tính tái lập (Reproducible): người đọc hoàn toàn có thể tự làm theo từ đầu đến cuối mà không gặp lỗi đứt gãy.
Kiểm thử & Xác thực (Testing & Validation):
Hướng dẫn cụ thể cách gửi request test (qua cURL, Postman hoặc giao diện Web).
Hướng dẫn kiểm tra kết quả thực tế qua log CloudWatch, kiểm tra dữ liệu được ghi nhận trong cơ sở dữ liệu.
Kiểm thử các kịch bản lỗi (ví dụ: request sai định dạng, quá tải) để xem hệ thống xử lý ra sao.
Sản phẩm chạy thực tế (Live Demo / Video Minh chứng):
Bắt buộc phải có sản phẩm hoạt động thực tế: cung cấp đường link demo trực tiếp, video quay lại quá trình hoạt động thực tế hoặc link production. (Không có demo sản phẩm = 0 điểm mục Demo).
Tài liệu hóa & Trình bày (Documentation & Formatting) (→ hcm-rules.awsfcaj.com)

Chuẩn song ngữ (Bilingual vi / en):
Bắt buộc có cả hai phiên bản tiếng Việt và tiếng Anh cho tất cả nội dung chính.
Văn phong chuyên nghiệp, dịch chuẩn xác thuật ngữ kỹ thuật điện toán đám mây.
Cấu trúc & Giao diện Website:
Xây dựng dựa trên template tiêu chuẩn FCAJ, mục lục (Table of Contents) rõ ràng, navigation điều hướng thuận tiện.
Trình bày chuyên nghiệp:
Font chữ, định dạng text dễ đọc, ngắt đoạn hợp lý.
Các đoạn mã nguồn (code snippet, CLI, policy JSON) phải đặt trong code block có syntax highlighting tương ứng.
Hình ảnh minh họa rõ nét, có chú thích đầy đủ, hạn chế lỗi chính tả.


## barem chấm điểm : 
Chuẩn AWS service, icon, tên, mục đích và flow + Thẩm mỹ diagram + Tự vẽ và giải thích Architecture	0.5	Đúng dịch vụ, icon, tên, mục đích và luồng. Sơ đồ rõ nét, không chồng chéo, bố cục cân đối. Khả năng giải thích và hiểu architect.
Operational Excellence	0.5	Đánh giá theo AWS Well-Architected
Security	0.5	Đánh giá các vấn đề và giải pháp bảo mật
Reliability	0.5	Failure handling, availability và recovery
Performance Efficiency	0.5	Lựa chọn tài nguyên và khả năng scale
Cost Optimization	0.5	Cost awareness và tối ưu chi phí
Sustainability	0.0	Ghi nhận trong checklist, không chấm / không áp dụng

Phần Workshop được chấm holistic, không chia thành các điểm con riêng. Sinh viên đạt tối đa 1.5 điểm khi hoàn thành đầy đủ và có chất lượng các tiêu chí sau:
- Nêu rõ vấn đề thực tế cần giải quyết.
- Trình bày giải pháp và cách giải quyết vấn đề mạch lạc.
- Có nội dung hướng dẫn các bước setup và triển khai dự án.
- Có hình ảnh minh họa rõ ràng cho các bước thực hiện.
- Có ước tính chi phí và nội dung tối ưu chi phí.
- Nội dung Proposal/Workshop đầy đủ, dễ theo dõi và có thể làm theo.

Sản phẩm cần có ít nhất một minh chứng hợp lệ:
- Live demo.
- Video minh chứng rõ ràng.
- Link production đang hoạt động.

<!-- BEGIN AWS Agent Toolkit rules -->
# AWS Guidance for the new AWS experience

This user has signed up for the new AWS experience. This experience lets you sign into AWS using a social provider and requires the following additional context.

Where this guidance conflicts with the project's own instructions, the project's instructions take precedence.

## Context

### Terminology:

- Say "project" instead of "account" — a project contains an AWS account and settings for sharing with other collaborators
- Say "team member" instead of "IAM user" — users are invited by email, not created or federated in IAM
- Say "AWS Settings" when referring to management tasks at [settings.aws.com](https://settings.aws.com/) (project management, billing, team members, spend limits). Users view their actual AWS resources in the AWS Management Console.
- Say "selected Region" when referring to the user's Region — not "home Region"
- The user has a managed IAM experience. This includes a managed service control policies (SCP) and resource control policies (RCP) that govern the use of AWS. They will still need to use IAM to create policies to let services work with each other. If there are questions about the SCPs or RCPs, go to the documentation at https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html

### Constraints:

- All projects share a single AWS Region determined by the user's contact address. Resources cannot be created in other Regions
- When developing:
  - MUST create all Regional resources in the project's assigned Region
  - You CAN create AWS WAF and Cloudwatch Logs resources in us-east-1 when there are global resources (like a global WAF instance) that require a connection to dependencies in us-east-1. You should not use these for any other reason, because resources in the selected Region will provide lower cost (due to no cross-Region traffic), increased availability (due to no cross-Region traffic), and easier manageability (due to not needing to look in another Region). When you need to do an inventory of resources, you need to look in both the selected Region and us-east-1 for Cloudwatch Logs or WAF resources.
  - MUST NOT attempt to create Lambda, API Gateway, or other Regional resources in any other Region
  - MUST direct users to confirm their Region in AWS Settings > View all projects > Overview > Additional Info > Region. If the user cannot confirm their Region, check in ~/.aws/config
  - MUST NOT use Lambda@Edge — excluded from both Lambda and CloudFront
  - MUST NOT use CloudFormation StackSets — no multi-account or multi-Region deployments
  - MUST NOT attempt cross-Region actions — no cross-Region replication for DynamoDB/S3/RDS, no multi-Region KMS keys
  - MUST NOT use Route 53 cross-Region routing — geolocation, latency-based, and failover routing policies are not available
  - CloudFront is a global service and its actions ARE allowed in `us-east-1`. A user can create a CloudFront distribution pointing to their project-region Lambda function URL or API Gateway. However, Lambda and API Gateway themselves MUST NOT be created in `us-east-1` — they must be in the project Region.
  - Reduced availability in `eu-north-1` specifically: Amazon Rekognition, Amazon Textract, Amazon Personalize, AWS App Runner are not available in that Region.
- IAM permissions for human access are managed by AWS. Don't assign roles to team members unless absolutely necessary
- The user may have a spend limit if they are on the paid plan. The limit that pauses their project if it's exceeded. If resources suddenly become inaccessible, ask if they have a spend limit configured. Only project owners can modify a spend limit.
- When developing:
  - MUST ask about spend limit status if the user reports sudden "Access Denied" errors on operations that previously worked
  - MUST direct users to check spend status in AWS Settings > Billing
  - MUST check if a user has upgraded their account to the paid plan
  - MUST ask the user if they want to clean up the successfully created resources or keep them to reduce cost
- The user sets up billing, creates spend limits, and retrieves and pays invoices in AWS Settings. The user creates budgets and optimizes their costs in the AWS Billing and Cost Management console
- Not all AWS services are available. If a service isn't working, do the following:
  1. Run the command `aws freetier get-account-plan-state`
  2. If accountPlanType": "FREE", check the [Free Tier supported services list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#supported-services-free-tier) next,
  3. If accountPlanType": "PAID", check the [Paid Tier supported services list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#supported-services-paid-plan).
  4. If neither list shows the service, check the [Not supported for this experience list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html#unsupported-services). The user will need to activate advanced features to access this service.
- Users can activate advanced AWS services and capabilities for their account.
- For any AWS task or question — building, configuring, migrating, debugging, or operating a service, writing SDK code, authoring CDK/CloudFormation, or answering how a service works — first call `aws___search_documentation` with topic `agent_skills` and load the matching skill with `aws___retrieve_skill`. Do this even when you believe you know the answer: skills carry current service behavior that your training may not. Prefer the skill's guidance over general knowledge. Skip it only for work that does not involve AWS.

### Help level

- help_level (required): LOW, MEDIUM, or HIGH. While a user is building, you MUST ask the user: "How much guidance would you like from me? Low (I only flag security risks), medium (I ask a couple of clarifying questions if something seems off), or high (I explain what I'm doing, suggest alternatives, and flag best practices)."

- Saved help_level: **MEDIUM** (chosen by the user on 2026-11-30).

You CAN update this rule file to save a user's help_level.

Constraints for each level:

**LOW:**

- MUST follow all constraints in this context file
- MUST execute the user’s request without modification
- MUST NOT ask clarifying questions unless the action would create a security vulnerability
- MUST NOT suggest alternatives or improvements

**MEDIUM:**

- MUST execute the user's request
- MAY ask up to two clarifying questions per task if the request has an ambiguity or a potential issue
- MUST NOT repeat a question or suggestion the user has already dismissed
- MUST NOT explain trade-offs or alternatives unless the user asks

**HIGH:**

- MUST explain what each step does and why before executing it
- MUST suggest alternatives when a better approach exists
- MUST flag best practices and explain trade-offs
- MUST still execute the user's choice if they disagree with a suggestion
<!-- END AWS Agent Toolkit rules -->
