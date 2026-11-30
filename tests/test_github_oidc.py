"""Guardrails for the GitHub OIDC deploy role template; nothing is deployed."""
from pathlib import Path

import yaml

TEMPLATE = Path(__file__).resolve().parents[1] / 'infra' / 'github-oidc.yaml'


class CfnLoader(yaml.SafeLoader):
    """Keep CloudFormation short-form tags (!Sub, !Ref ...) as plain tagged values."""


def _tagged(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return {'Fn::' + suffix: loader.construct_scalar(node)}
    if isinstance(node, yaml.SequenceNode):
        return {'Fn::' + suffix: loader.construct_sequence(node, deep=True)}
    return {'Fn::' + suffix: loader.construct_mapping(node, deep=True)}


CfnLoader.add_multi_constructor('!', _tagged)
DOC = yaml.load(TEMPLATE.read_text(encoding='utf-8'), Loader=CfnLoader)
RES = DOC['Resources']


def statements():
    for name in ('CorePolicy', 'ServicesPolicy'):
        yield from RES[name]['Properties']['PolicyDocument']['Statement']


def test_trust_is_limited_to_audience_main_branch_and_environment():
    trust = RES['DeployRole']['Properties']['AssumeRolePolicyDocument']['Statement'][0]
    assert trust['Action'] == 'sts:AssumeRoleWithWebIdentity'
    cond = trust['Condition']
    assert cond['StringEquals']['token.actions.githubusercontent.com:aud'] == 'sts.amazonaws.com'
    subs = cond['StringLike']['token.actions.githubusercontent.com:sub']
    assert len(subs) == 4
    joined = ' '.join(s['Fn::Sub'] for s in subs)
    assert 'ref:refs/heads/${DeployBranch}' in joined and 'environment:${DeployEnvironment}' in joined
    prefixes = ('repo:${GitHubOwner}/${GitHubRepo}:',
                'repo:${GitHubOwner}@${GitHubOwnerId}/${GitHubRepo}@${GitHubRepoId}:')
    assert all(s['Fn::Sub'].startswith(prefixes) for s in subs)
    assert sum(s['Fn::Sub'].startswith(prefixes[1]) for s in subs) == 2, 'immutable-ID subjects present'
    assert not any('*' in s['Fn::Sub'] for s in subs), 'no wildcard in the subject claim'


def test_oidc_provider_is_optional_and_audience_is_sts():
    provider = RES['GitHubOidcProvider']
    assert provider['Condition'] == 'CreateProvider'
    assert provider['Properties']['ClientIdList'] == ['sts.amazonaws.com']


def test_no_wildcard_actions_and_star_resources_are_region_pinned():
    for st in statements():
        actions = st['Action'] if isinstance(st['Action'], list) else [st['Action']]
        assert not any(a == '*' or a.endswith(':*') for a in actions), st['Sid']
        if st['Resource'] == '*':
            assert 'aws:RequestedRegion' in st['Condition']['StringEquals'], st['Sid']


def test_iam_is_limited_to_app_prefix_and_pass_role_to_lambda_only():
    iam = [s for s in statements() if any(a.startswith('iam:') for a in s['Action'] if isinstance(s['Action'], list)) or str(s['Action']).startswith('iam:')]
    assert iam
    for st in iam:
        assert st['Resource']['Fn::Sub'].endswith(':role/${AppStackName}-*'), st['Sid']
    pass_role = next(s for s in iam if s['Action'] == 'iam:PassRole')
    assert pass_role['Condition']['StringEquals']['iam:PassedToService'] == 'lambda.amazonaws.com'
    all_actions = [a for s in iam for a in (s['Action'] if isinstance(s['Action'], list) else [s['Action']])]
    assert not any(a.startswith(('iam:AttachRolePolicy', 'iam:CreatePolicy', 'iam:PutRolePermissionsBoundary')) for a in all_actions)


def test_deploy_role_cannot_edit_itself():
    """Its name must fall outside the ${AppStackName}-* prefix that the IAM statements may manage."""
    name = RES['DeployRole']['Properties']['RoleName']['Fn::Sub']
    assert name.startswith('github-deploy-')


def test_event_source_mapping_create_is_scoped_to_app_functions():
    create = [s for s in statements() if s['Action'] == 'lambda:CreateEventSourceMapping']
    assert len(create) == 1
    arn_like = create[0]['Condition']['ArnLike']['lambda:FunctionArn']['Fn::Sub']
    assert arn_like.endswith(':function:${AppStackName}-*')
    assert create[0]['Condition']['StringEquals']['aws:RequestedRegion'] == {'Fn::Ref': 'AWS::Region'}
