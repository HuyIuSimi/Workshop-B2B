"""Helpers shared by the deploy, cleanup and seed scripts.

Everything here is about one rule: only touch AWS resources that carry the
ServiceDesk ownership tags and match the locally recorded deployment.
"""
import json
from pathlib import Path
import time

from botocore.exceptions import ClientError

PROJECT_TAG = 'ServiceDesk'
MISSING_BUCKET_CODES = {'404', 'NoSuchBucket'}
POLL_SECONDS = 10


def tags_to_dict(items):
    """Turn an AWS [{'Key': k, 'Value': v}, ...] tag list into a plain dict."""
    return {item['Key']: item['Value'] for item in items}


def artifact_bucket_name(stack, account, region):
    """Bucket name is derived from stack/account/region, so a record from another account never matches."""
    return f'{stack}-artifacts-{account}-{region}'


def deployment_path(root):
    return Path(root) / '.local' / 'deployment.json'


def load_deployment(root):
    """Read the deployment record written by deploy.py (.local/deployment.json)."""
    return json.loads(deployment_path(root).read_text(encoding='utf-8'))


def is_missing_stack(exc):
    """True only for CloudFormation's 'stack does not exist' error; AccessDenied etc. are not 'missing'."""
    return exc.response['Error']['Code'] == 'ValidationError' and 'does not exist' in str(exc)


def is_missing_bucket(exc):
    return exc.response['Error']['Code'] in MISSING_BUCKET_CODES


def describe_stack_or_none(cf, name):
    """Return the stack description, or None when the stack does not exist."""
    try:
        return cf.describe_stacks(StackName=name)['Stacks'][0]
    except ClientError as exc:
        if is_missing_stack(exc):
            return None
        raise


def stack_is_owned(stack):
    return tags_to_dict(stack.get('Tags', [])).get('Project') == PROJECT_TAG


def assert_bucket_owned(s3, bucket, stack, message='Bucket ownership tags do not match.'):
    """Return False if the bucket is missing, True if its tags match, and raise on a tag mismatch."""
    try:
        tags = tags_to_dict(s3.get_bucket_tagging(Bucket=bucket)['TagSet'])
    except ClientError as exc:
        if is_missing_bucket(exc):
            return False
        raise
    if tags.get('Project') != PROJECT_TAG or tags.get('Stack') != stack:
        raise RuntimeError(message)
    return True


def wait_until(check, interval=POLL_SECONDS):
    """Call check() until it returns something other than None, sleeping between attempts."""
    while True:
        result = check()
        if result is not None:
            return result
        time.sleep(interval)
