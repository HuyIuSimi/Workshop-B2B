"""Preview first; explicit execution removes only the recorded workshop resources."""
import argparse
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from aws_common import (artifact_bucket_name, assert_bucket_owned, describe_stack_or_none,
                        is_missing_stack, load_deployment, stack_is_owned, wait_until)

ROOT = Path(__file__).resolve().parents[1]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--confirm-stack')
    return parser.parse_args()


def preview(cf, identity, name, region, bucket, stack):
    """Print what would be deleted. Deletes nothing."""
    print('Identity:', identity['Arn'])
    print('Stack:', name, 'Region:', region)
    print('Artifact bucket:', bucket)
    if stack:
        for page in cf.get_paginator('list_stack_resources').paginate(StackName=name):
            for item in page['StackResourceSummaries']:
                print(item['ResourceType'], item.get('PhysicalResourceId', item['LogicalResourceId']))


def delete_stack(cf, name):
    """Delete the stack and wait until it is gone; stop if CloudFormation reports DELETE_FAILED."""
    cf.delete_stack(StackName=name)

    def check():
        try:
            state = cf.describe_stacks(StackName=name)['Stacks'][0]['StackStatus']
        except ClientError as exc:
            if is_missing_stack(exc):
                return True
            raise
        print('CloudFormation:', state, flush=True)
        if state == 'DELETE_FAILED':
            raise RuntimeError('Deletion failed. Inspect stack events before removing artifact bucket.')
        return None

    wait_until(check)


def empty_and_delete_bucket(s3, bucket):
    # This workflow creates an unversioned artifact bucket. Refuse to erase
    # a versioned bucket if someone has changed it outside this workflow.
    if s3.get_bucket_versioning(Bucket=bucket).get('Status'):
        raise RuntimeError('Bucket versioning changed; inspect and clean it manually.')
    for page in s3.get_paginator('list_objects_v2').paginate(Bucket=bucket):
        items = [{'Key': item['Key']} for item in page.get('Contents', [])]
        if items:
            deleted = s3.delete_objects(Bucket=bucket, Delete={'Objects': items, 'Quiet': True})
            if deleted.get('Errors'):
                raise RuntimeError('Some artifacts could not be deleted.')
    s3.delete_bucket(Bucket=bucket)


def main():
    args = parse_args()
    config = load_deployment(ROOT)
    region = config['region']
    session = boto3.Session(profile_name=args.profile or config.get('profile'), region_name=region)
    identity = session.client('sts').get_caller_identity()
    name, bucket = config['stack'], config['artifactBucket']
    if bucket != artifact_bucket_name(name, identity['Account'], region):
        raise RuntimeError('Artifact bucket does not match the recorded stack/current account/region.')
    cf, s3 = session.client('cloudformation'), session.client('s3')

    # Ownership checks run before anything is printed or deleted.
    stack = describe_stack_or_none(cf, name)
    bucket_exists = assert_bucket_owned(s3, bucket, name,
                                        'Bucket ownership tags do not match. No resources were deleted.')
    if stack and not stack_is_owned(stack):
        raise RuntimeError('Stack ownership tag does not match.')

    preview(cf, identity, name, region, bucket, stack)
    if not args.execute:
        print('PREVIEW ONLY. No resources deleted. Use --execute --confirm-stack with the exact stack name after grading.')
        return
    if args.confirm_stack != name:
        raise RuntimeError('Explicit stack-name confirmation required.')
    if stack:
        delete_stack(cf, name)
    if bucket_exists:
        empty_and_delete_bucket(s3, bucket)
    print('Recorded stack and artifact bucket removed. Inspect manual backups/restored tables separately.')


if __name__ == '__main__':
    main()
