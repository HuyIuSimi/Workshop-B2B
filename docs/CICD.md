# CI/CD with GitHub Actions and AWS OIDC / CI/CD bang GitHub Actions va AWS OIDC

Status / Trang thai: the pipeline is authored and validated locally (tests, lint, build). It has **not** run on GitHub yet and nothing has been deployed through it. / Pipeline da viet va kiem tra cuc bo; **chua** chay tren GitHub va chua deploy lan nao qua pipeline.

---

## English

### 1. Pipeline overview

```text
 developer --push/PR--> GitHub --> [CI workflow: ci.yml]
                                      |- secret-scan  (gitleaks)
                                      |- frontend     (npm ci, tsc + vite build)
                                      '- backend      (pytest, regenerate template.json + git diff, cfn-lint x2)
 push to main / manual --> [Deploy workflow: deploy.yml]
                              1. ci (reuses ci.yml) must be green
                              2. deploy job, environment "production", concurrency lock
                                 - GitHub OIDC token -> AWS STS AssumeRoleWithWebIdentity -> role github-deploy-<stack>
                                 - python scripts/deploy.py --phase all   (infra + Amplify hosting)
                                 - python scripts/smoke_public.py          (website 200, anonymous API 401)
```

- No AWS access key is stored anywhere. The job receives 1-hour credentials from the OIDC role.
- The deploy job runs only when the repository variable `AWS_DEPLOY_ROLE_ARN` is set; otherwise a notice job explains why it was skipped, so the first push is safe.
- `scripts/deploy.py` reads `AWS_REGION` and `ALERT_EMAIL` from the environment in CI; locally you still pass `--profile`, `--region`, `--alert-email`.
- The authenticated test with the company-B isolation check (`scripts/smoke.mjs`) needs passwords typed in a terminal, so it is **not** run in CI. Run it locally after `seed.py`.

### 2. Variables (Settings > Secrets and variables > Actions > Variables)

| Name | Required | Value |
|---|---|---|
| `AWS_DEPLOY_ROLE_ARN` | yes | Output `DeployRoleArn` of the `servicedesk-github-oidc` stack |
| `AWS_REGION` | yes | Selected Region of the project (AWS Settings > View all projects > Overview > Additional Info > Region). The local `~/.aws/config` shows `ap-southeast-2`; confirm it. |
| `ALERT_EMAIL` | yes | Mailbox for alarm and budget emails. You set it; it is deliberately not stored in the repository. |

There are no secrets to create. Create the GitHub Environment `production` (Settings > Environments > New environment), optionally with *Required reviewers* for a manual approval before every deploy.

### 3. One-time AWS setup (CloudFormation, recommended)

Template: `infra/github-oidc.yaml`. It creates the OIDC provider `token.actions.githubusercontent.com` (parameter `CreateOidcProvider`; use `false` plus `ExistingOidcProviderArn` if your project already has one) and the role `github-deploy-<stack>`.

Trust policy: audience `sts.amazonaws.com`, and subject only branch `main` or environment `production` of your repo. GitHub now sends the subject with immutable numeric IDs, e.g. `repo:<owner>@<ownerId>/<repo>@<repoId>:environment:production`; the template accepts that form (pinned to your IDs) and the legacy `repo:<owner>/<repo>:...` form. Get the IDs from `https://api.github.com/users/<owner>` and `https://api.github.com/repos/<owner>/<repo>` (field `id`). If the deploy fails with `Not authorized to perform sts:AssumeRoleWithWebIdentity`, look up the failed `AssumeRoleWithWebIdentity` event in CloudTrail: its `userName` is the exact subject GitHub sent.

```powershell
$aws = ".\.local\aws-cli\Amazon\AWSCLIV2\aws.exe"
& $aws sts get-caller-identity --profile workshop      # sign in first through your own CLI/SSO flow
& $aws cloudformation deploy `
  --template-file infra/github-oidc.yaml `
  --stack-name servicedesk-github-oidc `
  --parameter-overrides GitHubOwner=<owner> GitHubRepo=<repo> GitHubOwnerId=<ownerId> GitHubRepoId=<repoId> `
  --capabilities CAPABILITY_NAMED_IAM `
  --region <selected-region> --profile workshop
& $aws cloudformation describe-stacks --stack-name servicedesk-github-oidc `
  --query "Stacks[0].Outputs" --region <selected-region> --profile workshop
```

Then set the variables:

```powershell
gh variable set AWS_DEPLOY_ROLE_ARN --body "<DeployRoleArn output>"
gh variable set AWS_REGION --body "<selected-region>"
gh variable set ALERT_EMAIL --body "<your mailbox>"
```

### 4. Same setup by hand in the Console (alternative)

1. IAM > Identity providers > Add provider > OpenID Connect. Provider URL `https://token.actions.githubusercontent.com`, Audience `sts.amazonaws.com`. Add provider. (Skip if it already exists.)
2. IAM > Roles > Create role > Web identity. Choose that provider, audience `sts.amazonaws.com`, GitHub organization = your user/org, repository `servicedesk-workshop`, branch `main`.
3. Attach permissions. Do not use AdministratorAccess; copy the two policies from `infra/github-oidc.yaml` (`CorePolicy`, `ServicesPolicy`) as customer managed policies, replacing the `!Sub` placeholders with your account id, Region and stack name.
4. Name the role `github-deploy-servicedesk-workshop`. After creating it, edit the trust policy and make the `sub` list match the four subjects in `infra/github-oidc.yaml` (immutable-ID and legacy forms, branch `main` and environment `production`).
5. Copy the role ARN into the GitHub variable `AWS_DEPLOY_ROLE_ARN`.

### 5. Running and reading the pipeline

- Create the repository, push, open the **Actions** tab. Each run shows the jobs `secret-scan`, `frontend`, `backend` (CI) and `deploy`.
- Click a job, then a step, to read its log. `deploy` prints the CloudFormation status and the Amplify job state; the run **Summary** lists the website URL.
- Manual run: Actions > Deploy > Run workflow.
- After the first successful deploy: confirm the SNS subscription email, run `python scripts/deploy.py --profile workshop --region <selected-region> --phase config` (read-only: writes `.local/deployment.json` from the CI-deployed stack), then `python scripts/seed.py --profile workshop` (add `--generate` if the terminal cannot read hidden input; passwords then live only in the git-ignored `.local/demo-accounts.json`), then `node scripts/smoke.mjs`, then record evidence in `docs/EVIDENCE.md`.

### 6. Rollback

- Code: `git revert <commit>` on `main` and push. The pipeline redeploys the previous behaviour (Lambda code is content-hashed, so the older zip is reused).
- CloudFormation rolls a failed update back automatically. For a stuck stack, read Events in the CloudFormation console and fix the cause; never delete resources blindly.
- Frontend: redeploy a revert commit; Amplify keeps its deployment history.
- Emergency stop: remove the variable `AWS_DEPLOY_ROLE_ARN` (the deploy job is skipped) or delete the OIDC stack (section 7).

### 7. Cleanup

1. Application stack: `python scripts/cleanup.py --profile workshop` previews; `--execute --confirm-stack servicedesk-workshop` deletes it and the artifact bucket (the pipeline never does this).
2. OIDC stack, only after step 1 because this role is what deploys: `aws cloudformation delete-stack --stack-name servicedesk-github-oidc --region <selected-region> --profile workshop`. A provider created by this stack is deleted with it; an existing provider you passed in is left alone.
3. Delete the GitHub repository variables and the `production` environment.

### 8. Security notes

- The deploy role can create and edit IAM roles named `<stack>-*` (needed for the Lambda role), pass them only to Lambda, and cannot attach managed policies or modify itself. Anyone who can push to `main` can therefore change what the Lambda role allows. Protect `main` (branch protection, pull-request review) and use *Required reviewers* on `production`.
- Cognito `CreateUserPool` and some CloudWatch/Logs actions do not support narrower resource scoping; they are limited to the project and the selected Region.
- Only the selected Region is used; no cross-Region resources, StackSets or Lambda@Edge.

---

## Tieng Viet

### 1. Tong quan pipeline

Luong giong so do o phan tieng Anh: CI (`ci.yml`) chay tren moi push/PR gom `secret-scan` (gitleaks), `frontend` (npm ci, tsc + vite build), `backend` (pytest, sinh lai `template.json` va `git diff`, cfn-lint). Deploy (`deploy.yml`) chay khi push len `main` hoac chay tay: CI phai xanh, sau do job `deploy` (environment `production`, khoa concurrency) dung token OIDC cua GitHub de assume role `github-deploy-<stack>`, chay `python scripts/deploy.py --phase all`, roi `python scripts/smoke_public.py` (website 200, API an danh 401).

- Khong luu access key AWS o bat ky dau; job nhan credential tam 1 gio tu role OIDC.
- Job deploy chi chay khi da dat variable `AWS_DEPLOY_ROLE_ARN`; neu chua, job thong bao "skipped" nen push dau tien an toan.
- Trong CI, `deploy.py` doc `AWS_REGION` va `ALERT_EMAIL` tu moi truong; chay local van dung `--profile --region --alert-email`.
- Test co dang nhap va kiem tra co lap cong ty B (`scripts/smoke.mjs`) can nhap mat khau trong terminal nen **khong** chay trong CI; hay chay tay sau `seed.py`.

### 2. Bien can dat (Settings > Secrets and variables > Actions > Variables)

| Ten | Bat buoc | Gia tri |
|---|---|---|
| `AWS_DEPLOY_ROLE_ARN` | co | Output `DeployRoleArn` cua stack `servicedesk-github-oidc` |
| `AWS_REGION` | co | Region da chon cua project (AWS Settings > View all projects > Overview > Additional Info > Region). File `~/.aws/config` dang ghi `ap-southeast-2`, hay xac nhan lai. |
| `ALERT_EMAIL` | co | Email nhan canh bao alarm va budget. Ban tu dat, khong luu trong repo. |

Khong can tao secret. Tao GitHub Environment `production` (Settings > Environments > New environment); co the bat *Required reviewers* de duyet tay truoc moi lan deploy.

### 3. Thiet lap AWS mot lan (CloudFormation, khuyen nghi)

Template `infra/github-oidc.yaml` tao OIDC provider `token.actions.githubusercontent.com` (tham so `CreateOidcProvider`; neu project da co provider thi dat `false` va dien `ExistingOidcProviderArn`) va role `github-deploy-<stack>`. Trust policy: audience `sts.amazonaws.com`; subject chi gom branch `main` hoac environment `production` cua repo. GitHub hien gui subject kem ID so co dinh, vd `repo:<owner>@<ownerId>/<repo>@<repoId>:environment:production`; template chap nhan dang nay (ghim theo ID) va dang cu `repo:<owner>/<repo>:...`. Lay ID tai `https://api.github.com/users/<owner>` va `https://api.github.com/repos/<owner>/<repo>` (truong `id`). Neu deploy loi `Not authorized to perform sts:AssumeRoleWithWebIdentity`, xem su kien `AssumeRoleWithWebIdentity` that bai trong CloudTrail: truong `userName` chinh la subject GitHub da gui.

Dung cac lenh PowerShell o muc 3 phan tieng Anh (dang nhap truoc bang luong CLI/SSO cua ban; thay `<your-github-user>` va `<selected-region>`), sau do dat 3 variable bang `gh variable set` hoac tren giao dien GitHub.

### 4. Lam bang tay tren Console (phuong an khac)

1. IAM > Identity providers > Add provider > OpenID Connect; URL `https://token.actions.githubusercontent.com`, Audience `sts.amazonaws.com` (bo qua neu da co).
2. IAM > Roles > Create role > Web identity; chon provider tren, audience `sts.amazonaws.com`, GitHub organization = user/org cua ban, repository `servicedesk-workshop`, branch `main`.
3. Gan quyen: khong dung AdministratorAccess; tao 2 customer managed policy tu `CorePolicy` va `ServicesPolicy` trong `infra/github-oidc.yaml` (thay placeholder bang account id, Region, ten stack).
4. Dat ten role `github-deploy-servicedesk-workshop`, roi sua trust policy cho danh sach `sub` giong 4 subject trong `infra/github-oidc.yaml`.
5. Chep ARN role vao variable `AWS_DEPLOY_ROLE_ARN`.

### 5. Chay va xem log

- Tao repo, push, mo tab **Actions**: moi luot chay co cac job `secret-scan`, `frontend`, `backend` (CI) va `deploy`.
- Bam vao job roi tung step de xem log; `deploy` in trang thai CloudFormation va Amplify, phan **Summary** co URL website.
- Chay tay: Actions > Deploy > Run workflow.
- Sau lan deploy dau thanh cong: xac nhan email dang ky SNS, chay `python scripts/deploy.py --profile workshop --region <selected-region> --phase config` (chi doc: ghi `.local/deployment.json` tu stack do CI deploy), roi `python scripts/seed.py --profile workshop` (them `--generate` neu terminal khong nhap an duoc; mat khau chi nam trong `.local/demo-accounts.json`, da git-ignore), `node scripts/smoke.mjs`, roi ghi bang chung vao `docs/EVIDENCE.md`.

### 6. Rollback

- Code: `git revert <commit>` tren `main` roi push; pipeline deploy lai ban cu (zip Lambda dat ten theo hash nen dung lai duoc).
- CloudFormation tu rollback khi update loi; stack bi ket thi xem Events, sua nguyen nhan, khong xoa tai nguyen bua.
- Frontend: deploy lai bang commit revert; Amplify giu lich su deploy.
- Dung khan cap: xoa variable `AWS_DEPLOY_ROLE_ARN` (job deploy bi bo qua) hoac xoa stack OIDC.

### 7. Don dep

1. Stack ung dung: `python scripts/cleanup.py --profile workshop` de xem truoc; `--execute --confirm-stack servicedesk-workshop` de xoa stack va artifact bucket (pipeline khong bao gio tu lam viec nay).
2. Stack OIDC, chi sau buoc 1 vi can role nay de deploy: `aws cloudformation delete-stack --stack-name servicedesk-github-oidc --region <selected-region> --profile workshop`. Provider do stack tao se bi xoa theo; provider co san ban truyen vao duoc giu nguyen.
3. Xoa cac variable va environment `production` tren GitHub.

### 8. Luu y bao mat

- Role deploy tao/sua duoc IAM role ten `<stack>-*` (can cho role cua Lambda), chi PassRole cho Lambda, khong gan duoc managed policy va khong tu sua chinh no. Nguoi push duoc len `main` co the doi quyen cua role Lambda, vi vay hay bat branch protection, review PR va *Required reviewers* cho `production`.
- Mot so action (Cognito CreateUserPool, vai action CloudWatch/Logs) khong ho tro gioi han resource hep hon; chung bi gioi han theo project va Region da chon.
- Chi dung dung Region da chon; khong co tai nguyen cross-Region, StackSets hay Lambda@Edge.