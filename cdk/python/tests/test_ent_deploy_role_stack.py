import json
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk import assertions

from ent_deploy_role.ent_deploy_role_stack import EntDeployRoleStack


def _template(**props):
    app = cdk.App()
    stack = EntDeployRoleStack(
        app,
        "TestStack",
        ent_aws_account_arn="arn:aws:iam::123456789012:root",
        **props,
    )
    return assertions.Template.from_stack(stack)


def test_creates_four_functional_managed_policies():
    template = _template()
    # The permission set is split across four functional managed policies, all attached to the role.
    template.resource_count_is("AWS::IAM::ManagedPolicy", 4)
    for name in (
        "EntHomeAccessCompute",
        "EntHomeAccessData",
        "EntHomeAccessSecurity",
        "EntHomeAccessPlatform",
    ):
        template.has_resource_properties(
            "AWS::IAM::ManagedPolicy",
            {"ManagedPolicyName": name},
        )


def test_creates_role_with_default_name():
    template = _template()
    template.has_resource_properties(
        "AWS::IAM::Role",
        {"RoleName": "HomeProdAssumeAdmin"},
    )


def test_substitutes_account_arn_in_trust_policy():
    template = _template()
    template.has_resource_properties(
        "AWS::IAM::Role",
        {
            "AssumeRolePolicyDocument": assertions.Match.object_like({
                "Statement": assertions.Match.array_with([
                    assertions.Match.object_like({
                        "Principal": {"AWS": "arn:aws:iam::123456789012:root"},
                    }),
                ]),
            }),
        },
    )


def test_honors_role_name_override():
    template = _template(role_name="CustomRoleName")
    template.has_resource_properties(
        "AWS::IAM::Role",
        {"RoleName": "CustomRoleName"},
    )


def test_parameterizes_arns_by_partition():
    template = _template()
    template_json = json.dumps(template.to_json())
    # Permission-policy ARNs must resolve the partition via the AWS::Partition
    # pseudo-param rather than hardcoding the commercial `aws` partition.
    assert "AWS::Partition" in template_json
    assert "arn:aws:athena" not in template_json


def test_boundary_guard_attached_when_enabled():
    template = _template(
        permissions_boundary_arn="arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary",
    )
    template.resource_count_is("AWS::IAM::ManagedPolicy", 5)
    (role,) = template.find_resources("AWS::IAM::Role").values()
    assert len(role["Properties"]["ManagedPolicyArns"]) == 5

    (guard,) = [
        json.dumps(p["Properties"]["PolicyDocument"])
        for p in template.find_resources("AWS::IAM::ManagedPolicy").values()
        if p["Properties"]["ManagedPolicyName"] == "EntHomeAccessBoundaryGuard"
    ]
    assert "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary" in guard
    assert "<" not in guard, "a placeholder was left unsubstituted"


def test_no_role_listing_by_default():
    template = _template()
    assert "iam:ListRoles" not in json.dumps(template.to_json())
    names = [p["Properties"]["ManagedPolicyName"] for p in template.find_resources("AWS::IAM::ManagedPolicy").values()]
    assert "EntHomeAccessSsoRoleListing" not in names


def test_sso_role_listing_attached_when_enabled():
    template = _template(sso_role_listing_enabled=True)
    template.resource_count_is("AWS::IAM::ManagedPolicy", 5)
    ((logical_id, policy),) = [
        (k, p)
        for k, p in template.find_resources("AWS::IAM::ManagedPolicy").items()
        if p["Properties"]["ManagedPolicyName"] == "EntHomeAccessSsoRoleListing"
    ]
    want = json.loads((Path(__file__).resolve().parents[3] / "EntHomeAccess.sso-role-listing.json").read_text())
    assert policy["Properties"]["PolicyDocument"] == want
    (role,) = template.find_resources("AWS::IAM::Role").values()
    assert {"Ref": logical_id} in role["Properties"]["ManagedPolicyArns"]


def test_rejects_non_policy_boundary_arn():
    with pytest.raises(ValueError):
        _template(permissions_boundary_arn="arn:aws:iam::123456789012:role/NotAPolicy")
