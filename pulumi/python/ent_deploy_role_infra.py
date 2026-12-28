import re
from pathlib import Path

import pulumi
import pulumi_aws as aws

config = pulumi.Config()

ent_aws_account_arn = config.get("entAwsAccountArn") or "arn:aws:iam::051759900972:role/prod-uswest1-eks-pi-1-20251203221124633900000005"
role_name = config.get("roleName") or "HomeProdAssumeAdmin"
role_path = config.get("rolePath") or "/"
role_description = (
    config.get("roleDescription")
    or "Role that allows Ent Home to assume AdministratorAccess role"
)
permissions_boundary_arn = config.get("permissionsBoundaryArn") or ""
sso_role_listing_enabled = config.get_bool("ssoRoleListingEnabled") or False

POLICY_NAME_PREFIX = "EntHomeAccess"
POLICY_DESCRIPTION = (
    "Custom policy for permissions needed by Ent Home to deploy and manage "
    "resources in customer accounts. This policy is attached to the role that "
    "Ent Home assumes when deploying resources in customer accounts."
)

# The permission set is split across four functional managed policies so each stays under AWS's
# 6144-character managed-policy limit. Each entry is (authoritative file, name suffix); the policy
# is named f"{prefix}{suffix}" (EntHomeAccess{Compute,Data,Security,Platform}). The union of the
# four is the complete permission set. Keep this in lockstep with the Terraform
# statement_group map and the files.
POLICY_FILES = [
    ("EntHomeAccess.compute-network.json", "Compute"),
    ("EntHomeAccess.data-storage.json", "Data"),
    ("EntHomeAccess.identity-security.json", "Security"),
    ("EntHomeAccess.observability-platform.json", "Platform"),
]
# Suffix of the functional policy whose ARN backs the deprecated single-ARN `policyArn` export.
COMPAT_POLICY_SUFFIX = "Security"

# Resolve repo root: pulumi/python/ent_deploy_role_infra.py -> pulumi/python/ -> pulumi/ -> repo root
repo_root = Path(__file__).resolve().parents[2]
# Ties every taggable resource to the deploy-role release (version.txt, bumped by release-please).
# Merged last so caller tags cannot override it.
tags = {
    **(config.get_object("tags") or {}),
    "ent:deploy-role-version": (repo_root / "version.txt").read_text().strip(),
}
# The functional policy files hold the canonical (commercial) `arn:aws:` ARNs. Rewrite the
# partition to the one we're deploying into so the policies work in commercial and GovCloud
# (aws-us-gov) alike. Each file becomes its own managed policy, mirroring the Terraform module.
partition = aws.get_partition().partition
trust_json = (repo_root / "role.json").read_text().replace(
    "<ENT_AWS_ACCOUNT_ARN>", ent_aws_account_arn
)

policies = {}
for _filename, _suffix in POLICY_FILES:
    _policy_json = (repo_root / _filename).read_text().replace("arn:aws:", f"arn:{partition}:")
    policies[_suffix] = aws.iam.Policy(
        f"EntHomeAccess{_suffix}",
        name=f"{POLICY_NAME_PREFIX}{_suffix}",
        description=POLICY_DESCRIPTION,
        path="/",
        policy=_policy_json,
        tags=tags,
    )

def boundary_guard_policy(partition, boundary_arn):
    """Opt-in privilege-escalation guard: the BoundaryGuard policy JSON rendered from
    EntHomeAccess.boundary-guard.json, or None when boundary_arn is empty. Every role ent-platform
    creates falls under the e???????????????-* glob, so turn it on only once Ent Home sends the same
    boundary ARN for the tenant. See the README."""
    if not boundary_arn:
        return None
    # Same check as the Terraform variable's validation and the CloudFormation AllowedPattern.
    if not re.fullmatch(r"arn:aws[a-z-]*:iam::[0-9]{12}:policy/.+", boundary_arn):
        raise ValueError(f"permissionsBoundaryArn must be an IAM policy ARN, got {boundary_arn!r}")
    return (
        (repo_root / "EntHomeAccess.boundary-guard.json")
        .read_text()
        .replace("arn:aws:", f"arn:{partition}:")
        .replace("<PERMISSIONS_BOUNDARY_ARN>", boundary_arn)
    )


_guard_json = boundary_guard_policy(partition, permissions_boundary_arn)
guards = (
    {
        "BoundaryGuard": aws.iam.Policy(
            "EntHomeAccessBoundaryGuard",
            name=f"{POLICY_NAME_PREFIX}BoundaryGuard",
            description=POLICY_DESCRIPTION,
            path="/",
            policy=_guard_json,
            tags=tags,
        )
    }
    if _guard_json
    else {}
)

# Opt-in iam:ListRoles on *, for accounts Ent hosts: Ent Home lists the IAM Identity Center roles
# under /aws-reserved/sso.amazonaws.com/ to give Ent's SSO Admin and Developer roles EKS access.
# ListRoles cannot be scoped by resource, so customer-hosted installs leave it off. Kept in `guards`
# so it is attached and listed after the boundary guard.
if sso_role_listing_enabled:
    guards["SsoRoleListing"] = aws.iam.Policy(
        "EntHomeAccessSsoRoleListing",
        name=f"{POLICY_NAME_PREFIX}SsoRoleListing",
        description=POLICY_DESCRIPTION,
        path="/",
        policy=(repo_root / "EntHomeAccess.sso-role-listing.json").read_text(),
        tags=tags,
    )

role = aws.iam.Role(
    "EntDeployRole",
    name=role_name,
    path=role_path,
    description=role_description,
    assume_role_policy=trust_json,
    tags=tags,
)

# One attachment per functional policy.
attachments = {}
for _filename, _suffix in POLICY_FILES:
    attachments[_suffix] = aws.iam.RolePolicyAttachment(
        f"EntDeployRoleAttachment{_suffix}",
        role=role.name,
        policy_arn=policies[_suffix].arn,
    )
for _suffix, _guard in guards.items():
    attachments[_suffix] = aws.iam.RolePolicyAttachment(
        f"EntDeployRoleAttachment{_suffix}",
        role=role.name,
        policy_arn=_guard.arn,
    )

pulumi.export("roleArn", role.arn)
pulumi.export("roleName", role.name)
# Every policy attached to the role: the four functional ones, then the opt-in ones when on.
policy_arns = [policies[suffix].arn for _, suffix in POLICY_FILES] + [g.arn for g in guards.values()]
pulumi.export("policyArns", policy_arns)
# Backward-compat single ARN: EntHomeAccessSecurity. Deprecated -- use policyArns.
pulumi.export("policyArn", policies[COMPAT_POLICY_SUFFIX].arn)
