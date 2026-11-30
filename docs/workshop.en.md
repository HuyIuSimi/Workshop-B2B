# ServiceDesk: a B2B IT support portal on AWS

> Status: source and local checks exist. AWS deployment, real integration validation and production screenshots are pending. Follow the [evidence register](EVIDENCE.md); these instructions are not a claim that deployment has already succeeded.

## Contents

1. [Problem and scope](#1-problem-and-scope)
2. [Architecture and data](#2-architecture-and-data)
3. [Prerequisites](#3-prerequisites)
4. [Local setup](#4-local-setup)
5. [AWS deployment](#5-aws-deployment)
6. [Accounts and workflow](#6-accounts-and-workflow)
7. [Acceptance testing](#7-acceptance-testing)
8. [Operations and recovery](#8-operations-and-recovery)
9. [Cost](#9-cost)
10. [Cleanup](#10-cleanup)

## 1. Problem and scope

An IT service provider supports several businesses. Requests scattered across calls and messages make it hard to track ownership, conversations and completion. ServiceDesk lets business customers submit tickets, follow progress and exchange comments with the provider. Staff can see all requests and update their status. Customer companies are isolated by server-side authorization.

The one-day MVP includes login, paginated lists, ticket creation/detail, comments, history and `NEW → IN_PROGRESS → RESOLVED`. Two customer companies and one staff account are provisioned manually. Excluded: self-registration, uploads, email/SMS, AI, payments and realtime messaging.

Success requires the customer → staff → customer workflow on an actual HTTPS deployment, durable data after refresh, cross-company access denial, idempotent ticket creation, monitoring, a cost estimate and cleanup instructions. One functioning production link is the product evidence; localhost is not equivalent.

## 2. Architecture and data

Amplify Hosting serves a static React app. Cognito authenticates using SRP and issues access tokens. HTTP API validates JWT and scope. Lambda resolves the authenticated user sub to a server-managed profile containing company and role; client-supplied identity fields are not trusted. DynamoDB persists the data. CloudWatch keeps Lambda and HTTP API access logs for 14 days; four alarms (API `5xx`, Lambda errors, Lambda throttles, DynamoDB throttles) notify an Amazon SNS topic that emails the operator. Lambda sends AWS X-Ray traces, a CloudWatch dashboard shows health on one screen, and an AWS Budgets cost budget emails before spend exceeds the monthly limit.

Serverless services suit small, irregular workloads without VM administration. Cognito avoids a custom password store. There are no VPC-only dependencies, so this design does not create a VPC or NAT gateway. CORS restricts browser origins but is not an authorization boundary.

| Item | Key | Purpose |
|---|---|---|
| Profile | `USER#sub / PROFILE` | Server-controlled role and company |
| Ticket | `TICKET#id / META` | Content, status and version |
| Event | `TICKET#id / EVENT#time#uuid` | Comment or status transition |
| Idempotency marker | `USER#sub / IDEMP#key` | Prevent duplicate creation; seven-day TTL target |

CompanyIndex supports tenant lists; StaffIndex supports the provider-wide list. Lists use eventually consistent GSIs, while ticket detail reads are strongly consistent. A new ticket may briefly be absent from a list. TTL deletion is asynchronous and may retain markers longer than seven days.

### Realtime updates (no F5)

When a customer or staff member creates a ticket, replies or changes status, the other side sees it within about 1–2 seconds:

1. The browser opens an **API Gateway WebSocket API** (`wss://…/live?token=<access token>`). Lambda `servicedesk-workshop-ws` is a **REQUEST authorizer**: it checks `iss`/`client_id`/`token_use`, lets Cognito `GetUser` verify signature, expiry and revocation, then reads the profile to derive the scope `STAFF` or `COMPANY#<id>`.
2. `$connect` stores `WSCONN#<scope> / CONN#<connectionId>` (TTL ~2 h); `$disconnect` deletes it.
3. Every ticket write flows through **DynamoDB Streams** to Lambda `servicedesk-workshop-notify` (event filter accepts only `TICKET#` items).
4. The notifier posts `{type, ticketId, kind}` to connections of the **owning company** and staff; dead connections (410) are pruned.
5. The browser re-reads through the authenticated REST API. Frames carry no ticket data, so authorization stays in one place in the backend.

Why: WebSocket + Streams pushes immediately, avoids polling and is decoupled from the API path. Browsers cannot set WebSocket headers, so the token travels in the query string; the WebSocket stage therefore has **execution logging and data trace off**, and the Lambdas log structured, token-free events. A connection lives at most 2 hours; the client reconnects after 50 minutes and after network drops (backoff up to 30 s). There is no `Origin` check because the token lives in `sessionStorage`, not a cookie, so another site cannot open a connection on the user's behalf.

| Item | Key | Purpose |
|---|---|---|
| Realtime connection | `WSCONN#STAFF` or `WSCONN#COMPANY#id / CONN#connectionId` | Fan-out targets; TTL removes leftovers |

Draw the final diagram yourself using the [architecture guide](architecture-guide.md) and official AWS icons. Do not label an AI-generated final diagram as student-created work.

## 3. Prerequisites

- An AWS account with billing enabled; Region: your project's selected Region (this demo uses `ap-southeast-2`; see AWS Settings > View all projects > Overview > Additional Info > Region).
- Node.js 22+ compatible with Vite, npm, Python 3.11+, Git and internet access.
- AWS CLI v2 for SSO. Deployment uses the boto3 credential chain.
- A deployment identity able to manage CloudFormation, private S3 artifacts, Amplify, Cognito, Lambda, HTTP API, DynamoDB, CloudWatch Logs/Alarms/Dashboards, SNS, AWS Budgets (`budgets:ModifyBudget`, `budgets:ViewBudget`), HTTP API access logging (`logs:CreateLogDelivery`, `logs:PutResourcePolicy`, `logs:DescribeResourcePolicies`, `logs:DescribeLogGroups`) and the Lambda IAM role, including passing that role.
- An email inbox you can read during the workshop; it receives the alarm subscription confirmation and budget alerts.
- Deployment permissions differ from runtime permissions. Lambda receives only required access to this app's table/indexes and log group. Use an organization-approved deployment role; never give the runtime Lambda AdministratorAccess.
- Do not use root access keys or commit credentials, `.aws`, `.env` or `.local` files.

If your organization uses IAM Identity Center:

```powershell
aws configure sso --profile workshop
aws sso login --profile workshop
aws sts get-caller-identity --profile workshop
```

Use the organization's actual SSO details. Without SSO, follow its approved CLI authentication method. On the current workstation an extracted official CLI exists at `D:\Workshop2\.local\aws-cli\Amazon\AWSCLIV2\aws.exe`; this machine-specific directory is not tracked in the repo.

## 4. Local setup

From the repository root:

```powershell
npm ci
python -m pip install -r requirements.txt
python -m pytest -q
npm run build
python infra/template.py
npm run dev
```

Expect passing tests, `dist/` and generated `infra/template.json`. Tests use Moto DynamoDB mocks; they do not prove live AWS behavior. Local preview shows a login page with sign-in disabled until AWS configuration exists. There is no mock production login. To develop locally against AWS, fill `.env` using `.env.example`, explicitly add the local origin to infrastructure CORS and redeploy; production origin is the default allowed origin.

## 5. AWS deployment

```powershell
python scripts/deploy.py --profile workshop --phase identity
python scripts/deploy.py --profile workshop --phase all --alert-email you@example.com
```

Replace `you@example.com` with your own inbox. The address is a stack parameter, not written into code. Optional: `--budget-usd 10` changes the monthly budget (default 5).

**Confirm the alert subscription.** Within a few minutes AWS sends *AWS Notification - Subscription Confirmation*. Click **Confirm subscription**; until then no alarm email is delivered. In the SNS console the subscription of topic `servicedesk-workshop-alerts` must show *Confirmed*.

Verify the reported account/role before deployment. The script packages Lambda, uploads to a private artifact bucket, validates and deploys CloudFormation, builds the frontend using non-secret stack outputs, uploads it to Amplify and waits for `SUCCEED`. Default stack name is `servicedesk-workshop`; region/profile can be supplied explicitly.

Non-secret metadata is saved in `.local/deployment.json`. No passwords or tokens are saved there. `infra/template.py` generates the reviewable JSON template. The S3 artifact bucket is created outside the stack and requires separate cleanup. An interrupted local process does not imply that an AWS operation stopped; resume the same stack after checking its status.

Separate phases are also available:

```powershell
python scripts/deploy.py --profile workshop --phase infra --alert-email you@example.com
python scripts/deploy.py --profile workshop --phase hosting
```

In CloudFormation, inspect stack status, Resources and Outputs. Capture actual successful state. Open the printed WebsiteUrl; do not invent a domain or assume it works. CORS references the actual Amplify domain and SPA rewrite supports direct `/tickets/{id}` navigation.

## 6. Accounts and workflow

```powershell
python scripts/seed.py --profile workshop
```

The script privately prompts for a different password for each account. Use 12+ characters including upper/lowercase, number and symbol. Store passwords privately; rerunning the script resets these accounts' passwords.

| Username | Company | Role |
|---|---|---|
| `customer-a` | Lotus Studio | CUSTOMER |
| `customer-b` | River Logistics | CUSTOMER |
| `support-agent` | ServiceDesk | STAFF |

Sign in as customer-a and create a synthetic printer incident. Record the ticket ID. Sign out, log in as support-agent, add a comment and change status to In progress. Return as customer-a, refresh and verify persistence. Staff can then mark it Resolved.

Staff can access both customer companies. Supply demo credentials privately to reviewers, never in a public README or on the website. Shared workshop accounts are not a suitable identity model for real enterprise users.

## 7. Acceptance testing

After deployment and account provisioning:

```powershell
node scripts/smoke.mjs
```

The smoke script prompts for passwords privately, creates synthetic tickets and leaves them for evidence. It must not target real customer data. Also validate in a browser:

1. Correct and incorrect login on the HTTPS URL.
2. Create a ticket, reopen the page and confirm persistence.
3. Staff comments/status changes appear to the customer after refresh.
4. Company B opening company A's ticket URL receives not found without content leakage.
5. No-token API requests return 401; customer status updates return 403.
6. Same create payload/key returns the same ticket; changed payload with the same key returns 409.
7. Blank/oversized fields return 400; forged role/company fields cannot grant access.
8. A direct detail URL in a new tab works without a hosting 404.
9. Mobile layout and loading/empty/error states remain usable.
10. Alarm notification path: force one alarm into ALARM and confirm the email arrives, then let it return to OK on the next evaluation:

```powershell
aws cloudwatch set-alarm-state --profile workshop --region ap-southeast-2 --alarm-name servicedesk-workshop-5xx --state-value ALARM --state-reason "Workshop notification test"
```

11. Automated realtime check (uses `.local/demo-accounts.json` from `seed.py --generate`, or prompts for passwords):

```powershell
node scripts/smoke_realtime.mjs
```

It opens three WebSockets (customer-a, customer-b, support-agent) and checks: no token / garbage token / ID token are refused; staff is notified of a new ticket; customer-a is notified of the staff reply and status change; frames contain only `type`, `ticketId`, `kind`; **customer-b receives nothing**. Also verify with two browsers: the “Trực tiếp” badge in the top bar and DevTools > Network > WS showing `101`; blur the token in the URL on screenshots.

12. Open the `servicedesk-workshop-ops` dashboard (stack output `DashboardUrl`) after the smoke test and capture requests, latency and DynamoDB capacity. In X-Ray (CloudWatch > Traces) open one trace and show the Lambda and DynamoDB segments.

Do not copy access tokens into docs or screenshots. Server validation remains authoritative. Search is limited to loaded records and labeled accordingly. Server-side status filtering keeps reading (at most five DynamoDB pages per request) until the page is full, so a filtered page is not returned empty while matches remain; Load more continues from the cursor.

## 8. Operations and recovery

Inspect `/aws/lambda/servicedesk-workshop-api` in CloudWatch Logs using request IDs. Logs contain route, status and latency, not ticket content or tokens. API access logs in `/aws/apigateway/servicedesk-workshop-http` record request ID, route, status, latency, integration and authorizer errors and the user sub, never bodies or tokens. Seven alarms (`-5xx`, `-errors`, `-throttles`, `-dynamodb-throttles`, plus realtime `-ws-errors`, `-notify-errors`, `-notify-iterator-age`) send both ALARM and OK transitions to the SNS email topic. Realtime logs: `/aws/lambda/servicedesk-workshop-ws` (`ws.authorize` allow/deny with a reason code, `ws.connect`, `ws.disconnect`) and `/aws/lambda/servicedesk-workshop-notify` (`ws.notify` with sent/gone counts). If realtime lags, check `IteratorAge` on the dashboard; if a hint is lost, users still see correct data on reconnect because the client re-reads over REST. Start an investigation from the dashboard, follow the request ID into access logs and Lambda logs, then the X-Ray trace. There is no SMS or Slack alert.

HTTP API throttling is 5 requests/second with burst 10. The deploy script reserves five Lambda concurrency only if the account quota permits leaving at least 100 unreserved; otherwise it reports that no reservation was applied. Neither setting is a billing cap.

DynamoDB service failures become safe 503 responses. Ticket create retries retain their key while the payload is unchanged. Status and history writes share a conditional transaction, rejecting stale versions with 409. Comments do not have exactly-once semantics: after an ambiguous network failure, reload and check before sending again.

PITR is enabled. To recover data, restore an eligible time to a new DynamoDB table, wait for ACTIVE, validate data/indexes, plan the Lambda environment/IAM cutover, and update IaC to avoid drift. Preserve the old table until validation finishes. This is a recovery runbook, not a completed restore drill or measured RTO/RPO. Multi-region disaster recovery is out of scope.

## 9. Cost

Read [COST](COST.md) and run `python scripts/cost_estimate.py`. The budget calculation, including contingencies, is approximately $0.38 for one test day or $4.38 for a small month before discounts ($3.00 of it is the CloudWatch dashboard, which is about $1.38 for the month when the account's CloudWatch free tier covers it; realtime push adds about $0.36, mostly its 3 alarms). It is not measured billing; retain the $1–3 planning budget and complete a Pricing Calculator estimate before submission.

Include both GSIs, transactions, PITR, hosting transfer, logs, the four alarms, the dashboard and X-Ray. The stack's AWS Budgets budget emails at 80% of actual and 100% of forecast monthly spend; it alerts but does not cap spending. There are no idle VMs, NAT gateways or SMS workflows. Stopping browser use does not delete stored resources.

## 10. Cleanup

Only clean up after reviewers no longer need the production URL. Deleting the stack deletes the app, users and demo data.

```powershell
python scripts/cleanup.py --profile workshop
```

This first command previews the exact scope. Verify account, stack, app, table and artifact bucket. Then, when appropriate:

```powershell
python scripts/cleanup.py --profile workshop --execute --confirm-stack servicedesk-workshop
```

The script deletes the stack (including the SNS topic, alarms, dashboard, budget and both log groups), waits for completion, then empties/deletes only the recorded artifact bucket with matching ownership tags. It does not delete shared resources. Inspect restore tables/backups and manually added or retained resources separately. Check Billing by service afterward; billing data can lag.

## Submission evidence

Capture the actual states listed in [EVIDENCE](EVIDENCE.md), redact secrets, add the student-created diagram and verified production URL. Local tests and mock screenshots do not substitute for live evidence.
