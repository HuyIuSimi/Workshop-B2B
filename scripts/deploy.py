"""Deploy owned resources only. Uses existing boto3/AWS CLI/SSO credentials.

Phases:
  identity  - print the caller identity and stop.
  infra     - artifact bucket, Lambda package, CloudFormation stack, reserved concurrency.
  hosting   - build the frontend and publish it to Amplify, using the recorded stack outputs.
  all       - infra then hosting.
"""
import argparse
import hashlib
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import zipfile

import boto3
from botocore.exceptions import ClientError, NoCredentialsError, ProfileNotFound
import requests

ROOT = Path(__file__).resolve().parents[1]
# Explicit paths: tests load this file by path, so its own folder is not on sys.path.
sys.path.insert(0, str(ROOT / 'infra'))
sys.path.insert(0, str(ROOT / 'scripts'))
from template import template  # noqa: E402
from aws_common import (PROJECT_TAG, artifact_bucket_name, assert_bucket_owned,  # noqa: E402
                        deployment_path, describe_stack_or_none, is_missing_bucket,
                        load_deployment, stack_is_owned, wait_until)

INFRA_PHASES = {'infra', 'all'}
HOSTING_PHASES = {'hosting', 'all'}
AMPLIFY_BRANCH = 'main'
AMPLIFY_ACTIVE_STATES = {'PENDING', 'PROVISIONING', 'RUNNING'}
AMPLIFY_FAILED_STATES = {'FAILED', 'CANCELLED'}
RESERVED_CONCURRENCY = 5
# Lambda keeps 100 unreserved executions per account, so a reservation of 5 needs at least 105.
MIN_UNRESERVED_FOR_RESERVATION = 105


# --- CloudFormation helpers -------------------------------------------------

def wait_stack(cf, name):
    """Poll until the stack leaves *_IN_PROGRESS; return its outputs or raise on a failed status."""
    def check():
        stack = cf.describe_stacks(StackName=name)['Stacks'][0]
        status = stack['StackStatus']
        if status.endswith('_IN_PROGRESS'):
            print('CloudFormation:', status, flush=True)
            return None
        if status not in {'CREATE_COMPLETE', 'UPDATE_COMPLETE'}:
            print_failed_events(cf, name)
            raise RuntimeError('CloudFormation terminal status: ' + status)
        return {x['OutputKey']: x['OutputValue'] for x in stack.get('Outputs', [])}

    return wait_until(check)


def print_failed_events(cf, name):
    for event in cf.describe_stack_events(StackName=name)['StackEvents']:
        if event['ResourceStatus'].endswith('FAILED'):
            print(event['LogicalResourceId'], event.get('ResourceStatusReason', ''))


def owned_stack(cf, name):
    """Never adopt an unrelated stack merely because its name matches."""
    stack = describe_stack_or_none(cf, name)
    if stack is None:
        return None
    if not stack_is_owned(stack):
        raise RuntimeError('Existing stack lacks the ServiceDesk ownership tag; refusing to modify it.')
    return stack


def check_alert_email(email):
    """Alarms must reach a person; refuse to deploy monitoring that notifies nobody."""
    if not email or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        raise SystemExit('--alert-email is required for --phase infra/all (alarm and budget notifications).')
    return email


def stack_parameters(bucket, key, email, budget):
    return [{'ParameterKey': 'CodeBucket', 'ParameterValue': bucket},
            {'ParameterKey': 'CodeKey', 'ParameterValue': key},
            {'ParameterKey': 'AlertEmail', 'ParameterValue': email},
            {'ParameterKey': 'MonthlyBudgetUsd', 'ParameterValue': str(budget)}]


# --- CLI ---------------------------------------------------------------------

def default_region():
    """CI sets AWS_REGION; local runs keep working with an explicit --region."""
    return os.environ.get('AWS_REGION') or os.environ.get('AWS_DEFAULT_REGION') or 'us-east-1'


def parse_args(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', help='Optional. Omit in CI: boto3 then uses the OIDC credentials from the environment.')
    parser.add_argument('--region', default=default_region(),
                        help='Selected Region of the project (default: $AWS_REGION / $AWS_DEFAULT_REGION, else us-east-1).')
    parser.add_argument('--stack', default='servicedesk-workshop')
    parser.add_argument('--phase', choices=['identity', 'config', 'infra', 'hosting', 'all'], default='all',
                        help='config: read-only; write .local/deployment.json from an existing stack '
                             '(e.g. after a CI deploy) so seed.py and smoke.mjs can run locally.')
    parser.add_argument('--alert-email', default=os.environ.get('ALERT_EMAIL') or None,
                        help='Receives alarm and budget emails (required for infra/all; default: $ALERT_EMAIL, used by CI).')
    parser.add_argument('--budget-usd', type=int, default=5, help='Monthly cost budget for alerts (default 5).')
    return parser.parse_args(argv)


# --- infra phase ---------------------------------------------------------------

def ensure_artifact_bucket(s3, bucket, region, stack):
    """Create the private artifact bucket, or verify an existing one is ours, then (re)apply its settings."""
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as exc:
        if not is_missing_bucket(exc):
            raise
        opts = {'Bucket': bucket}
        if region != 'us-east-1':
            opts['CreateBucketConfiguration'] = {'LocationConstraint': region}
        s3.create_bucket(**opts)
    else:
        assert_bucket_owned(s3, bucket, stack,
                            'Existing artifact bucket lacks matching ownership tags; refusing to modify it.')
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        'BlockPublicAcls': True, 'IgnorePublicAcls': True, 'BlockPublicPolicy': True, 'RestrictPublicBuckets': True})
    s3.put_bucket_encryption(Bucket=bucket, ServerSideEncryptionConfiguration={
        'Rules': [{'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}]})
    s3.put_bucket_tagging(Bucket=bucket, Tagging={'TagSet': [{'Key': 'Project', 'Value': PROJECT_TAG},
                                                             {'Key': 'Stack', 'Value': stack}]})


LAMBDA_MODULES = ('app.py', 'realtime.py')


def lambda_archive():
    """Zip the backend modules deterministically (fixed order and timestamps) so the hash only changes with code."""
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zipped:
        for name in LAMBDA_MODULES:
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            zipped.writestr(info, (ROOT / 'backend' / name).read_bytes(), zipfile.ZIP_DEFLATED)
    return archive.getvalue()


def package_lambda(s3, bucket):
    """Zip the backend modules, upload under a content-hash key and return that key."""
    code = lambda_archive()
    key = 'lambda/' + hashlib.sha256(code).hexdigest() + '.zip'
    s3.put_object(Bucket=bucket, Key=key, Body=code, ContentType='application/zip')
    return key


def deploy_stack(cf, stack_name, existing, params):
    """Create, update or resume the stack and return its outputs once it settles."""
    stack_template = template()
    body = json.dumps(stack_template)
    (ROOT / 'infra' / 'template.json').write_text(json.dumps(stack_template, indent=2), encoding='utf-8')
    cf.validate_template(TemplateBody=body)
    request = {'StackName': stack_name, 'TemplateBody': body, 'Parameters': params,
               'Capabilities': ['CAPABILITY_IAM'], 'Tags': [{'Key': 'Project', 'Value': PROJECT_TAG}]}
    if existing and existing['StackStatus'] == 'ROLLBACK_COMPLETE':
        # A failed first create can only be deleted. The CI role deliberately has no DeleteStack.
        raise RuntimeError(f'Stack {stack_name} is ROLLBACK_COMPLETE (first create failed). Fix the cause, '
                           f'delete it by hand (CloudFormation console > Delete), then deploy again.')
    if existing and existing['StackStatus'].endswith('_IN_PROGRESS'):
        print('Resuming existing stack operation.', flush=True)
    elif existing:
        try:
            cf.update_stack(**request)
        except ClientError as exc:
            if 'No updates are to be performed' not in str(exc):
                raise
    else:
        cf.create_stack(**request)
    return wait_stack(cf, stack_name)


def run_infra_phase(cf, s3, args, bucket, config_path):
    existing = owned_stack(cf, args.stack)
    ensure_artifact_bucket(s3, bucket, args.region, args.stack)
    key = package_lambda(s3, bucket)
    params = stack_parameters(bucket, key, args.alert_email, args.budget_usd)
    outputs = deploy_stack(cf, args.stack, existing, params)
    config = {'stack': args.stack, 'region': args.region, 'profile': args.profile,
              'artifactBucket': bucket, 'outputs': outputs}
    config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    print('ACTION: open the "AWS Notification - Subscription Confirmation" email and click Confirm subscription, '
          'otherwise alarms are not delivered.', flush=True)
    return outputs


def write_config_from_stack(cf, args, bucket, config_path):
    """Read-only: record the outputs of an already deployed, owned stack. Creates or changes nothing in AWS."""
    if owned_stack(cf, args.stack) is None:
        raise RuntimeError(f'Stack {args.stack} not found in {args.region}. Deploy it first (CI or --phase all).')
    outputs = wait_stack(cf, args.stack)
    config = {'stack': args.stack, 'region': args.region, 'profile': args.profile,
              'artifactBucket': bucket, 'outputs': outputs}
    config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    return outputs


def load_recorded_outputs(cf, args, bucket):
    """For hosting-only runs: trust the local record only if it matches this stack, region and account."""
    config = load_deployment(ROOT)
    if config['stack'] != args.stack or config['region'] != args.region:
        raise RuntimeError('Local deployment record does not match requested stack/region.')
    if config['artifactBucket'] != bucket:
        raise RuntimeError('Deployment record belongs to another AWS account. Refusing to publish.')
    if owned_stack(cf, args.stack) is None:
        raise RuntimeError('Recorded deployment stack no longer exists.')
    return wait_stack(cf, args.stack)


def reserve_concurrency(lam, function_name):
    """Set a small concurrency only when the account quota allows a reservation."""
    limits = lam.get_account_settings()['AccountLimit']
    if limits.get('UnreservedConcurrentExecutions', 0) >= MIN_UNRESERVED_FOR_RESERVATION:
        lam.put_function_concurrency(FunctionName=function_name, ReservedConcurrentExecutions=RESERVED_CONCURRENCY)
        print('Reserved concurrency: 5')
    else:
        print('Small account concurrency quota: no reservation applied; HTTP API throttling remains 5 RPS / burst 10.')


# --- hosting phase -------------------------------------------------------------

def build_frontend(outputs):
    """Run the Vite build against the stack outputs and return dist/ as zip bytes."""
    env = os.environ.copy()
    env.update({'VITE_API_URL': outputs['ApiUrl'], 'VITE_USER_POOL_ID': outputs['UserPoolId'],
                'VITE_USER_POOL_CLIENT_ID': outputs['UserPoolClientId'],
                'VITE_WS_URL': outputs.get('WebSocketUrl', '')})
    npm = 'npm.cmd' if os.name == 'nt' else 'npm'
    subprocess.run([npm, 'run', 'build'], cwd=ROOT, env=env, check=True)
    dist = ROOT / 'dist'
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED) as zipped:
        for file in dist.rglob('*'):
            if file.is_file():
                zipped.write(file, file.relative_to(dist).as_posix())
    return payload.getvalue()


def amplify_job_status(amplify, app_id, job_id):
    return amplify.get_job(appId=app_id, branchName=AMPLIFY_BRANCH, jobId=job_id)['job']['summary']['status']


def resumable_job_id(amplify, app_id, checkpoint):
    """Return the checkpointed job id if that job is still running for this app, else None."""
    old = json.loads(checkpoint.read_text()) if checkpoint.exists() else None
    if not old or old['appId'] != app_id:
        return None
    if amplify_job_status(amplify, app_id, old['jobId']) in AMPLIFY_ACTIVE_STATES:
        return old['jobId']
    return None


def start_amplify_deployment(amplify, app_id, archive, checkpoint):
    deployment = amplify.create_deployment(appId=app_id, branchName=AMPLIFY_BRANCH)
    # Presigned URL stays in memory and must never be printed or persisted.
    uploaded = requests.put(deployment['zipUploadUrl'], data=archive,
                            headers={'Content-Type': 'application/zip'}, timeout=120)
    if not uploaded.ok:
        raise RuntimeError('Amplify archive upload failed (HTTP ' + str(uploaded.status_code) + ')')
    job_id = deployment['jobId']
    amplify.start_deployment(appId=app_id, branchName=AMPLIFY_BRANCH, jobId=job_id)
    checkpoint.write_text(json.dumps({'appId': app_id, 'jobId': job_id}))
    return job_id


def publish_to_amplify(amplify, app_id, archive, checkpoint):
    """Resume a running checkpointed job or upload a new one, then wait for it to succeed."""
    job_id = resumable_job_id(amplify, app_id, checkpoint)
    if job_id:
        print('Resuming existing Amplify deployment.', flush=True)
    else:
        job_id = start_amplify_deployment(amplify, app_id, archive, checkpoint)

    def check():
        state = amplify_job_status(amplify, app_id, job_id)
        print('Amplify:', state, flush=True)
        if state == 'SUCCEED':
            return state
        if state in AMPLIFY_FAILED_STATES:
            raise RuntimeError('Amplify deployment ' + state)
        return None

    wait_until(check)


# --- entry point -----------------------------------------------------------------

def main():
    args = parse_args()
    if args.phase in INFRA_PHASES:
        check_alert_email(args.alert_email)
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    identity = session.client('sts').get_caller_identity()
    print('AWS identity:', identity['Arn'], 'Region:', args.region, flush=True)
    if args.phase == 'identity':
        return
    local = ROOT / '.local'
    local.mkdir(exist_ok=True)
    config_path = deployment_path(ROOT)
    cf, s3 = session.client('cloudformation'), session.client('s3')
    bucket = artifact_bucket_name(args.stack, identity['Account'], args.region)

    if args.phase == 'config':
        outputs = write_config_from_stack(cf, args, bucket, config_path)
        print('Website:', outputs['WebsiteUrl'])
        print('Deployment metadata:', config_path)
        return
    if args.phase in INFRA_PHASES:
        outputs = run_infra_phase(cf, s3, args, bucket, config_path)
        reserve_concurrency(session.client('lambda'), outputs['FunctionName'])
    else:
        outputs = load_recorded_outputs(cf, args, bucket)

    if args.phase in HOSTING_PHASES:
        archive = build_frontend(outputs)
        publish_to_amplify(session.client('amplify'), outputs['AmplifyAppId'], archive, local / 'hosting-job.json')
        print('Website:', outputs['WebsiteUrl'])
        print('Next: seed demo accounts, run security/integration tests, verify browser workflow.')
    print('Deployment metadata:', config_path)


if __name__ == '__main__':
    try:
        main()
    except (NoCredentialsError, ProfileNotFound):
        print('AWS login/profile is not available. Sign in through your approved CLI/SSO flow, then rerun --phase identity. Do not paste credentials into chat.', file=sys.stderr)
        sys.exit(2)
