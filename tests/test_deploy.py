"""Deployment safety boundary checks; no AWS credentials are used."""
import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

spec = importlib.util.spec_from_file_location('deploy_script', Path(__file__).resolve().parents[1] / 'scripts' / 'deploy.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


def test_unrelated_stack_is_not_adopted():
    cf = Mock()
    cf.describe_stacks.return_value = {'Stacks': [{'Tags': [{'Key': 'Project', 'Value': 'OtherProject'}]}]}
    with pytest.raises(RuntimeError, match='ownership'):
        deploy.owned_stack(cf, 'servicedesk-workshop')
    cf.update_stack.assert_not_called()


def test_owned_stack_can_resume():
    cf = Mock()
    stack = {'Tags': [{'Key': 'Project', 'Value': 'ServiceDesk'}], 'StackStatus': 'CREATE_IN_PROGRESS'}
    cf.describe_stacks.return_value = {'Stacks': [stack]}
    assert deploy.owned_stack(cf, 'servicedesk-workshop') == stack


def test_rolled_back_first_create_stops_with_clear_message(monkeypatch):
    cf = Mock()
    monkeypatch.setattr(deploy, 'template', lambda: {'Resources': {}})
    monkeypatch.setattr(deploy.Path, 'write_text', lambda *a, **k: None)
    with pytest.raises(RuntimeError, match='ROLLBACK_COMPLETE'):
        deploy.deploy_stack(cf, 'servicedesk-workshop', {'StackStatus': 'ROLLBACK_COMPLETE'}, [])
    cf.update_stack.assert_not_called()
    cf.create_stack.assert_not_called()


def test_missing_stack_and_access_denied_are_distinguished():
    cf = Mock()
    cf.describe_stacks.side_effect = ClientError({'Error': {'Code': 'ValidationError', 'Message': 'Stack does not exist'}}, 'DescribeStacks')
    assert deploy.owned_stack(cf, 'servicedesk-workshop') is None
    cf.describe_stacks.side_effect = ClientError({'Error': {'Code': 'AccessDenied', 'Message': 'Not authorized'}}, 'DescribeStacks')
    with pytest.raises(ClientError):
        deploy.owned_stack(cf, 'servicedesk-workshop')


def test_cli_reads_ci_environment_and_profile_is_optional(monkeypatch):
    monkeypatch.setenv('AWS_REGION', 'ap-southeast-2')
    monkeypatch.setenv('ALERT_EMAIL', 'ops@example.com')
    args = deploy.parse_args(['--phase', 'all'])
    assert args.profile is None
    assert args.region == 'ap-southeast-2'
    assert args.alert_email == 'ops@example.com'


def test_explicit_flags_override_ci_environment(monkeypatch):
    monkeypatch.setenv('AWS_REGION', 'ap-southeast-2')
    monkeypatch.setenv('ALERT_EMAIL', 'ops@example.com')
    args = deploy.parse_args(['--region', 'eu-west-1', '--alert-email', 'a@example.org'])
    assert (args.region, args.alert_email) == ('eu-west-1', 'a@example.org')


def test_empty_alert_email_variable_is_rejected(monkeypatch):
    """GitHub passes an unset variable as an empty string; deploy must stop instead of creating alarms nobody reads."""
    monkeypatch.setenv('ALERT_EMAIL', '')
    args = deploy.parse_args(['--phase', 'infra'])
    with pytest.raises(SystemExit):
        deploy.check_alert_email(args.alert_email)


def test_config_phase_records_outputs_without_changing_the_stack(tmp_path):
    cf = Mock()
    cf.describe_stacks.return_value = {'Stacks': [{
        'Tags': [{'Key': 'Project', 'Value': 'ServiceDesk'}], 'StackStatus': 'CREATE_COMPLETE',
        'Outputs': [{'OutputKey': 'WebsiteUrl', 'OutputValue': 'https://main.example.amplifyapp.com'}]}]}
    args = deploy.parse_args(['--phase', 'config', '--region', 'ap-southeast-2', '--profile', 'workshop'])
    path = tmp_path / 'deployment.json'
    outputs = deploy.write_config_from_stack(cf, args, 'bucket', path)
    assert outputs['WebsiteUrl'].startswith('https://')
    import json
    assert json.loads(path.read_text())['region'] == 'ap-southeast-2'
    cf.create_stack.assert_not_called()
    cf.update_stack.assert_not_called()


def test_config_phase_refuses_missing_stack(tmp_path):
    cf = Mock()
    cf.describe_stacks.side_effect = ClientError(
        {'Error': {'Code': 'ValidationError', 'Message': 'Stack with id x does not exist'}}, 'DescribeStacks')
    args = deploy.parse_args(['--phase', 'config', '--region', 'ap-southeast-2'])
    with pytest.raises(RuntimeError, match='not found'):
        deploy.write_config_from_stack(cf, args, 'bucket', tmp_path / 'd.json')


def test_lambda_archive_contains_both_modules_and_is_deterministic():
    import io
    import zipfile
    first, second = deploy.lambda_archive(), deploy.lambda_archive()
    assert first == second
    assert zipfile.ZipFile(io.BytesIO(first)).namelist() == ['app.py', 'realtime.py']
