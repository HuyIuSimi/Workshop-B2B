# ServiceDesk delivery status

Target: public AWS HTTPS URL, real Cognito/API/Lambda/DynamoDB, working B2B isolation and bilingual workshop.

- [x] G0 Inspect workspace: empty; Node/Python/Git available.
- [ ] AWS authentication: no local AWS config or credentials found. Await user sign-in.
- [x] G1 CloudFormation authored; generated JSON passes cfn-lint. AWS provisioning pending.
- [x] G2 Ticket/comment/status APIs; 11 meaningful mocked-DynamoDB tests pass. Live API validation pending.
- [ ] G3 Responsive frontend built; local login inspected. Amplify deployment pending authentication.
- [ ] G4 Integration tests on actual AWS URL and browser verification.
- [ ] G5 vi/en workshop and reproducible COST written; actual Calculator estimate and production screenshots pending.
- [ ] Student draws architecture with official icons and explains it.

Deployment cannot be claimed without actual AWS authentication and live evidence.
Use Python deployment scripts + CloudFormation instead of requiring SAM CLI; infrastructure remains reproducible.

AWS CLI: official MSI signature verified (Amazon Web Services). System install exited 1603; administrative extraction succeeded into `.local/aws-cli/Amazon/AWSCLIV2/aws.exe`. No system install success is claimed.

Local frontend/browser issue found and fixed: Cognito dependency required `globalThis` mapping in Vite. Login page now renders; full authenticated UI awaits AWS.

Follow-up audit: AWS profile `workshop` is still absent. Added deployment ownership/account checks before modifying a matching stack or publishing. Expanded live smoke test to create a company-B control ticket, wait for GSI visibility and inspect every list page. Local checks now pass 14 tests (11 backend + 3 deployment safety); live smoke remains unrun.

Well-Architected follow-up (2026-11-30): added SNS email alerting on 4 alarms (API 5xx, Lambda errors/throttles, DynamoDB throttles), AWS Budgets cost alert, HTTP API access logs, Lambda X-Ray tracing, CloudWatch dashboard, 14-day retention, CSP/HSTS headers, SNS topic policy; fixed filtered list pagination returning short/empty pages. deploy.py now requires --alert-email. Local checks: 23 tests pass, cfn-lint clean. Not deployed; SNS subscription confirmation and alarm email still need live verification.

CI/CD (2026-11-30): added `.github/workflows/ci.yml` and `deploy.yml` (OIDC, no static keys), `infra/github-oidc.yaml` (OIDC provider + least-privilege deploy role, cfn-lint clean), `scripts/smoke_public.py`, env/CLI support in `deploy.py` (`AWS_REGION`, `ALERT_EMAIL`, optional `--profile`), docs/CICD.md. Local: 34 tests pass, cfn-lint clean for both templates, build passes.
- [ ] GitHub repo created and pushed (needs `gh` installed and logged in, or manual repo creation by the user).
- [ ] OIDC stack `servicedesk-github-oidc` deployed (needs the GitHub owner name; the AWS project currently has no OIDC provider and no CloudFormation stacks in ap-southeast-2).
- [ ] GitHub variables AWS_DEPLOY_ROLE_ARN / AWS_REGION / ALERT_EMAIL set; `production` environment created.
- [ ] First Actions run green (CI and Deploy). Not run yet; no deployment is claimed.
CI/CD live (2026-11-30): GitHub Actions run Deploy #6 (commit 91c33e1) green via OIDC role `github-deploy-servicedesk-workshop`; stack `servicedesk-workshop` CREATE_COMPLETE in ap-southeast-2. Verified: https://main.djnsb6eoe70dr.amplifyapp.com returns 200 and renders the login page; anonymous GET /me on https://1wzjuzxpx5.execute-api.ap-southeast-2.amazonaws.com returns 401; 4 alarms OK. Fixed on the way: gitleaks false positive, GitHub immutable-ID OIDC subject, missing handler permissions (Budgets/API GW tags and others), Amplify Branch AppId. Seeded 3 demo users (seed.py --generate) and ran authenticated smoke against the live API: 19/19 checks passed, including cross-company isolation. Still pending: SNS subscription confirmation (PendingConfirmation), browser walkthrough and screenshots in docs/EVIDENCE.md.

Realtime push (2026-11-30): API Gateway WebSocket + REQUEST authorizer (Cognito GetUser) + DynamoDB Streams notifier, deployed by Deploy #10 (commit f45c5dc) in one UPDATE_COMPLETE. Live `node scripts/smoke_realtime.mjs`: 8/8 passed (token refusals, staff gets created, customer gets reply and status, frames only {type,ticketId,kind}, other company receives nothing). First run failed only because the new stream mapping had not started polling yet. Logs Insights `/eyJ|token=/` over ws/notify/api log groups: 0 hits. 7 alarms OK. Live CSP connect-src allows only this wss API. Still pending: two-browser screenshots (docs/EVIDENCE.md 09a-09d).
