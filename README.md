# ServiceDesk · AWS B2B workshop

Customer IT support portal: Cognito login, company-isolated tickets, comments and staff status updates. React/TypeScript frontend; Python Lambda; HTTP API; DynamoDB; Amplify Hosting; CloudWatch.

**Current status:** local implementation, build and mocked DynamoDB tests completed. AWS authentication, live deployment, integration validation and production screenshots are still pending. There is no verified production URL yet.

## Start here

- [Vietnamese workshop](docs/workshop.vi.md)
- [English workshop](docs/workshop.en.md)
- [Cost estimate and assumptions](docs/COST.md)
- [Architecture drawing guide](docs/architecture-guide.md)
- [Evidence and rubric checklist](docs/EVIDENCE.md)
- [CI/CD (GitHub Actions + OIDC), vi/en](docs/CICD.md)
- [Progress checklist](PLAN.md)

## Local checks

```powershell
npm ci
python -m pip install -r requirements.txt
npm run build
python -m pytest -q
python infra/template.py
```

`npm run dev` opens a local login preview. Without AWS configuration it intentionally cannot sign in; there is no fake auth or mock production data. Use `.env.example` for local configuration. Default infrastructure CORS allows production origin only; explicitly add an owned local origin in the template if needed for authenticated local development, then redeploy.

## Deploy with an authenticated AWS profile

```powershell
python scripts/deploy.py --profile workshop --phase identity
python scripts/deploy.py --profile workshop --phase all --alert-email you@example.com
python scripts/seed.py --profile workshop
```

If the stack was deployed by CI, first record its outputs locally (read-only):

```powershell
python scripts/deploy.py --profile workshop --region ap-southeast-2 --phase config
```

The deployment script prints the actual Amplify URL only after hosting deployment succeeds. Seed prompts privately for passwords (if your terminal cannot read hidden input, use `python scripts/seed.py --profile workshop --generate`: random passwords go only to the git-ignored `.local/demo-accounts.json`, which `node scripts/smoke.mjs` also reads); never put passwords into command arguments, source files, screenshots, or chat. Use only synthetic demo information.

Infrastructure source: `infra/template.py`; generated reviewable template: `infra/template.json`. The deployment artifact bucket is outside the stack and must be removed separately during cleanup. No cleanup runs automatically.

## CI/CD

GitHub Actions: `.github/workflows/ci.yml` (secret scan, `tsc` + `vite build`, pytest, template regeneration drift check, cfn-lint) and `.github/workflows/deploy.yml` (push to `main` or manual run; needs CI green; AWS access through GitHub OIDC, no static keys; `deploy.py --phase all`, then `scripts/smoke_public.py`). The deploy job is skipped until the repository variable `AWS_DEPLOY_ROLE_ARN` exists. One-time AWS setup: `infra/github-oidc.yaml`. Full guide, variables, rollback and cleanup: [docs/CICD.md](docs/CICD.md). Status: pipeline validated locally only; it has not run on GitHub and nothing has been deployed through it.

## Known limits

- One service provider, manually provisioned customer companies, no self-registration.
- Ticket creation is idempotent; comments are not guaranteed exactly-once after an ambiguous network failure. Reload and check before re-sending a comment.
- GSI lists are eventually consistent. Detail reads are strongly consistent; refresh a list if a newly created ticket is not yet visible.
- Status filtering is paginated; an empty page can still have a next cursor. The UI retains “Tải thêm”. Text search applies only to loaded records and is labeled accordingly.
- Single region, no disaster recovery drill yet. PITR is configured, but restore has not been demonstrated.
- Four CloudWatch alarms email the `--alert-email` address through SNS after you confirm the subscription email; an AWS Budgets budget emails at 80% actual / 100% forecast. No SMS or Slack alerts.
- This is a deployed workshop MVP once validated, not an audited enterprise production service.
