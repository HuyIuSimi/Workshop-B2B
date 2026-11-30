# COST / Dự toán chi phí

Region: **ap-southeast-2** (deployed stack). Rates below are the published **us-east-1** reference rates; Sydney rates are typically somewhat higher, so confirm each line in AWS Pricing Calculator for ap-southeast-2. Price review: **2026-11-30**. Currency: USD, excluding tax. This is a reproducible planning estimate, not an actual AWS bill or a saved AWS Pricing Calculator estimate. Live resource usage has not been measured.

## Workload / Kịch bản tải

| Input / Đầu vào | One day / Một ngày | 30 days / 30 ngày |
|---|---:|---:|
| Active users / Người dùng hoạt động | 3 | 3 |
| HTTP API + Lambda requests | 1,000 | 10,000 |
| Lambda RAM / average duration | 256 MB / 500 ms | 256 MB / 500 ms |
| DynamoDB billed WRUs, includes index/transaction allowance | 3,000 | 15,000 |
| DynamoDB billed RRUs | 5,000 | 30,000 |
| Table + GSI storage | 0.03 GB | 0.03 GB |
| PITR capacity budget allocation | 1 GB | 1 GB |
| Amplify stored assets | 0.01 GB | 0.01 GB |
| Frontend transfer out | 0.1 GB | 0.5 GB |
| Logs ingestion | 0.005 GB | 0.05 GB |
| Log retention | 14 days | 14 days |
| Standard CloudWatch alarms | 4 | 4 |
| CloudWatch dashboard | 1 | 1 |
| API access log lines (~400 bytes each) | 1,000 | 10,000 |
| X-Ray traces (Lambda active tracing) | 1,000 | 10,000 |
| SNS alarm emails | 20 | 20 |
| AWS Budgets cost budget (no actions) | 1 | 1 |
| Optional hosted build allowance | 10 minutes | 10 minutes |
| Realtime: WebSocket connection minutes | 1,440 | 43,200 |
| Realtime: WebSocket messages (push + connects) | 1,000 | 15,000 |
| Realtime: ws/notify Lambda invocations (256 MB, 200 ms) | 600 | 17,000 |
| Realtime: extra standard alarms | 3 | 3 |

500 ms is an assumption, not a benchmark. Lambda uses arm64; the estimate deliberately uses the higher published x86 first-tier rate as a conservative compute allowance. The deployment builds locally, so hosted build minutes may be zero. PITR allocation of 1 GB is a conservative budget input, not a claim about a minimum billing size. DynamoDB storage/input sizes and request multipliers must be updated from real measurements.

500 ms là giả định, chưa phải số đo. Script build frontend trên máy; 10 phút build là khoản dự phòng. Đơn vị ghi đã dự phòng transaction, hai GSI và kích thước item; không lấy số ticket làm số WRU. Phần PITR 1 GB là giả định dự phòng, không khẳng định mức tính phí tối thiểu.

## Rates / Đơn giá tham chiếu

| Item | Rate | Source |
|---|---:|---|
| HTTP API, first usage tier | $1 / million requests | [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/) |
| Lambda requests | $0.20 / million | [Lambda pricing](https://aws.amazon.com/lambda/pricing/) |
| Lambda compute budget rate | $0.0000166667 / GB-second | [Lambda pricing](https://aws.amazon.com/lambda/pricing/) |
| DynamoDB Standard on-demand writes / reads | $0.625 / million WRU; $0.125 / million RRU | [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/) |
| DynamoDB storage / PITR | $0.25 / GB-month; $0.20 / GB-month | [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/) |
| Amplify storage / delivery / standard build | $0.023 / GB-month; $0.15 / GB; $0.01 / minute | [Amplify pricing](https://aws.amazon.com/amplify/pricing/) |
| Cognito Lite, first paid direct-user tier | $0.0055 / MAU | [Cognito pricing](https://aws.amazon.com/cognito/pricing/) |
| CloudWatch log ingest / archive / standard alarm | $0.50 / GB; $0.03 / GB-month; $0.10 / alarm-month | [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) |
| CloudWatch dashboard | $3 / dashboard-month (first 3 in free tier) | [CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/) |
| X-Ray traces recorded | $5 / million (first 100,000 / month free tier) | [X-Ray pricing](https://aws.amazon.com/xray/pricing/) |
| SNS email notifications | $2 / 100,000 | [SNS pricing](https://aws.amazon.com/sns/pricing/) |
| AWS Budgets without actions | Free | [AWS Budgets FAQs](https://aws.amazon.com/aws-cost-management/aws-budgets/faqs/) |
| API Gateway WebSocket messages / connection minutes | $1 / million; $0.25 / million minutes | [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/) |
| DynamoDB Streams read by a Lambda trigger | No charge | [DynamoDB pricing](https://aws.amazon.com/dynamodb/pricing/) |
| S3 Standard artifact storage / PUT | $0.023 / GB-month; $0.005 / 1,000 | [S3 pricing](https://aws.amazon.com/s3/pricing/) |

## Recalculate / Tính lại

```powershell
python scripts/cost_estimate.py
```

The exact line items and totals are generated in [cost-estimate.json](cost-estimate.json). Current result: **$0.38 for one test day, $4.38 for 30 days**. Realtime push adds about **$0.36/month**, mostly its 3 alarms ($0.30); WebSocket traffic itself is about $0.03. The CloudWatch dashboard is $3.00 of the 30-day total; in an account still within the CloudWatch free tier (3 dashboards) the 30-day figure is about **$1.38**.

Kết quả hiện tại: **$0.38 cho một ngày, $4.38 cho 30 ngày**. Realtime push thêm khoảng **$0.36/tháng**, chủ yếu là 3 alarm ($0.30); bản thân lưu lượng WebSocket chỉ khoảng $0.03. Dashboard CloudWatch chiếm $3.00; nếu tài khoản còn free tier (3 dashboard) thì 30 ngày khoảng **$1.38**.

The exact line items and totals are regenerated by the script. An extra $0.10 per scenario is a contingency for small transfer/operations; it is not a quoted AWS tariff. The result includes these allowances and does not apply Free Tier or credits. Use **$1–3 as a demo budget target**, not a cap.

Kết quả chi tiết nằm trong JSON. Khoản $0.10 là dự phòng thao tác/truyền dữ liệu nhỏ, không phải đơn giá AWS. Không trừ Free Tier hoặc credits trong phép tính; mục tiêu $1–3 không giới hạn hóa đơn thực tế.

## AWS Pricing Calculator evidence still required

Open [AWS Pricing Calculator](https://calculator.aws/). Select the same region and enter the workload above for each service. Add backup/storage and logs; account for two DynamoDB indexes and transactional write units. Use Lambda arm64's displayed regional price for the final calculator estimate. Save/share the estimate and capture its summary. If a service is unavailable in Calculator, retain the official pricing URL and arithmetic for that component rather than silently dropping it.

Mở Calculator, nhập các thông số trên, lưu link chia sẻ và chụp bảng tổng hợp. Với dịch vụ không có trong Calculator, kèm cách tính từ trang giá chính thức. Chưa có link estimate được lưu; không được dùng tài liệu này để khẳng định đã có minh chứng Calculator.

## Optimization / Tối ưu

Realtime push uses event-driven fan-out instead of client polling: an idle open tab costs only connection minutes ($0.25/million), not repeated API + Lambda + DynamoDB reads. Stream reads by the Lambda trigger are free; frames are tiny hints (<1 KB) and stale hints older than 60 s are dropped instead of being stored in a DLQ.

Push realtime thay cho polling: tab mở không phát sinh request API/Lambda/DynamoDB lặp lại, chỉ tính phút kết nối. Lambda đọc DynamoDB Streams miễn phí; tin push rất nhỏ, tin cũ hơn 60 giây bị bỏ thay vì lưu DLQ.

Static hosting, no provisioned concurrency, DynamoDB on-demand, 14-day logs, pagination, limited payload sizes and manual demo accounts reduce ongoing consumption. Avoid SMS, SSR, WAF add-ons, EC2, NAT Gateway and custom domains in this MVP. Delete the Amplify app and artifact bucket after grading. Check account-specific free allowances separately; Cognito free MAUs may be shared across the account/organization. API throttling and budget alerts are not hard spending limits.

Cost guardrail in the stack: an **AWS Budgets** cost budget (default $5/month, `--budget-usd`) emails at 80% of actual and 100% of forecast spend. Budgets without actions are free. Monitoring choices were sized for cost: 4 standard alarms ($0.40/month) instead of high-resolution alarms, one dashboard (free tier covers 3), 14-day log retention instead of never-expire, X-Ray within its free tier at workshop traffic. The dashboard, alarms, topic, budget and log groups are deleted with the stack.

Rào chắn chi phí trong stack: **AWS Budgets** (mặc định $5/tháng, tham số `--budget-usd`) gửi email khi chi phí thực tế đạt 80% và dự báo đạt 100%. Budget không có action là miễn phí. Giám sát được chọn theo chi phí: 4 alarm chuẩn ($0.40/tháng), một dashboard (free tier có 3), giữ log 14 ngày, X-Ray nằm trong free tier. Dashboard, alarm, SNS topic, budget và log group bị xóa cùng stack.

Frontend tĩnh, xử lý theo request, log ngắn, phân trang và giới hạn payload giúp kiểm soát chi phí. Kiểm tra Free Tier thực tế của tài khoản. Sau chấm bài, thực hiện clean-up; ngừng truy cập website không xóa phí lưu trữ/alarm.
