# Evidence register / Sổ minh chứng

Status date: 2026-11-30. Local tests do not prove AWS deployment.

| Requirement | Current evidence | Remaining evidence |
|---|---|---|
| Frontend build | `npm run build` passed | Production serving actual bundle |
| Tenant security | 13 mocked-DynamoDB tests passed (incl. filtered pagination) | Repeat via actual JWT-protected HTTP API |
| Deployment template | `cfn-lint` schema check passed | CloudFormation CREATE_COMPLETE/UPDATE_COMPLETE |
| Deployment ownership boundary | 3 local tests passed; unrelated stack rejected, missing stack distinguished from access denial | Actual deployment under the intended AWS account |
| Login visual | Local browser screenshot inspected | Cognito sign-in on production |
| Create/comment/status | Backend transaction tests passed | Browser workflow with persisted AWS data |
| Live link | None | Actual HTTPS URL, refreshed route, independent browser session |
| Monitoring | 4 alarms -> SNS email, API access logs, X-Ray tracing, dashboard, 14-day retention defined; 7 template guardrail tests passed | Confirmed SNS subscription, received test alarm email, dashboard and X-Ray trace from real traffic |
| Cost guardrail | AWS Budgets budget (80% actual / 100% forecast) defined in template | Budget visible in Billing console |
| Recovery | PITR configured | Restore drill or explicit untested recovery limitation |
| Cost | Sources and reproducible calculation | Calculator estimate link/screenshot, account Free Tier verification |
| vi/en guide | Written as runnable instructions | Follow it against real deployment and amend observed differences |
| Architecture | Drawing instructions | Student-owned editable diagram + explanation |

## Screenshot list / Danh sách ảnh cần chụp

Capture only actual deployment/UI states. Redact account identifiers if sharing publicly and never capture passwords/tokens.

- `01-stack-complete.png`: CloudFormation status + resource names / stack triển khai thành công.
- `02-cognito.png`: User Pool and public app client configuration / cấu hình đăng nhập, không secret.
- `03-login.png`: production HTTPS login page / trang đăng nhập production.
- `04-customer-ticket.png`: ticket created by company A / ticket mới được lưu thật.
- `05-staff-response.png`: staff comment and changed status / phản hồi và trạng thái mới.
- `06-tenant-isolation.png`: company B denied access to company A's ticket / kết quả 404 hợp lệ, không lộ token.
- `07-cloudwatch.png`: matching request log + API access log line / log Lambda và access log cùng request ID.
- `07b-alarm-email.png`: SNS subscription *Confirmed* + received alarm email after `set-alarm-state` / email cảnh báo nhận được.
- `07c-dashboard.png`: `servicedesk-workshop-ops` dashboard after smoke test / dashboard vận hành.
- `07d-xray.png`: one X-Ray trace with Lambda and DynamoDB segments / trace X-Ray.
- `07e-budget.png`: AWS Budgets budget and its alert thresholds / ngân sách và ngưỡng cảnh báo.
- `08-cost.png`: saved Calculator estimate / bảng dự toán.
- `architecture.png`: student-created architecture / sơ đồ tự vẽ.

There are no production screenshots yet. Do not substitute mock screenshots.

## Realtime push evidence / Minh chứng realtime

- `09a-realtime-two-browsers.png`: customer-a and support-agent side by side; a reply appears without F5 / phản hồi hiện ra không cần F5.
- `09b-realtime-ws-101.png`: DevTools > Network > WS `101 Switching Protocols` and frames `{type, ticketId, kind}` (blur the token / che token).
- `09c-realtime-smoke.png`: `node scripts/smoke_realtime.mjs` output, 8 checks passed, customer-b received nothing.
- `09d-realtime-dashboard.png`: dashboard WebSocket and notifier widgets, IteratorAge near 0.

## Rubric mapping / Đối chiếu barem

- Architecture 0.5: official names/icons, actual flows, student ownership, readable diagram.
- Operational Excellence 0.5: reproducible IaC, structured logs + API access logs, 4 alarms with SNS email, dashboard, X-Ray tracing, documented deploy/check/cleanup.
- Security 0.5: Cognito access token, server-side authorization, tenant isolation, scoped IAM, CSP + HSTS headers, SNS topic policy scoped to CloudWatch in this account with TLS required.
- Reliability 0.5: idempotent create, conditional status transaction, 503 handling, PITR recovery plan.
- Performance Efficiency 0.5: indexed queries, pagination, bounded payloads, measured latency still pending.
- Cost Optimization 0.5: cost assumptions, serverless, AWS Budgets alert, log retention, cleanup, no idle VMs.
- Sustainability: low idle compute, short retention, no unnecessary assets/resources.
- Workshop holistic 1.5: problem, solution, reproducible steps, real images, cost, clear bilingual documentation.
- Product evidence: one working production link with reviewer credentials supplied privately.

No score is guaranteed. Report what was actually configured and tested.
