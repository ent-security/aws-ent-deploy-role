import json
import re
from pathlib import Path
from typing import Mapping, Optional

import aws_cdk as cdk
from aws_cdk import aws_iam as iam
from constructs import Construct

_DEFAULTS = {
    "ent_aws_account_arn": "arn:aws:iam::051759900972:role/prod-uswest1-eks-pi-1-20251203221124633900000005",
    "role_name": "HomeProdAssumeAdmin",
    "role_path": "/",
    "role_description": "Role that allows Ent Home to assume AdministratorAccess role",
    "policy_name_prefix": "EntHomeAccess",
    "policy_description": (
        "Custom policy for permissions needed by Ent Home to deploy and manage "
        "resources in customer accounts. This policy is attached to the role that "
        "Ent Home assumes when deploying resources in customer accounts."
    ),
}

# The permission set is split across four functional managed policies so each stays under AWS's
# 6144-character managed-policy limit. Each entry is (authoritative file, name suffix); the policy
# is named f"{prefix}{suffix}" (default EntHomeAccess{Compute,Data,Security,Platform}). The union of
# the four is the complete permission set. Keep this in lockstep with the Terraform
# statement_group map and the files.
_POLICY_FILES = [
    ("EntHomeAccess.compute-network.json", "Compute"),
    ("EntHomeAccess.data-storage.json", "Data"),
    ("EntHomeAccess.identity-security.json", "Security"),
    ("EntHomeAccess.observability-platform.json", "Platform"),
]

# Same check as the Terraform variable's validation and the CloudFormation AllowedPattern.
_BOUNDARY_ARN_RE = re.compile(r"arn:aws[a-z-]*:iam::[0-9]{12}:policy/.+")

# Suffix of the functional policy whose ARN backs the deprecated single-ARN `policy_arn` output.
_COMPAT_POLICY_SUFFIX = "Security"


class EntDeployRoleStack(cdk.Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        ent_aws_account_arn: Optional[str] = None,
        role_name: Optional[str] = None,
        role_path: Optional[str] = None,
        role_description: Optional[str] = None,
        ent_tags: Optional[Mapping[str, str]] = None,
        permissions_boundary_arn: Optional[str] = None,
        sso_role_listing_enabled: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        ent_aws_account_arn = ent_aws_account_arn or _DEFAULTS["ent_aws_account_arn"]
        role_name = role_name or _DEFAULTS["role_name"]
        role_path = role_path or _DEFAULTS["role_path"]
        role_description = role_description or _DEFAULTS["role_description"]

        # Resolve repo root: cdk/python/ent_deploy_role/ -> cdk/python/ -> cdk/ -> repo root
        repo_root = Path(__file__).resolve().parents[3]
        # The functional policy files hold the canonical (commercial) `arn:aws:` ARNs. Rewrite the
        # partition to the AWS::Partition pseudo-param so the synthesized policies work in commercial
        # and GovCloud (aws-us-gov) alike. Each file becomes its own managed policy, mirroring the
        # Terraform module.
        managed_policies = {}
        for filename, suffix in _POLICY_FILES:
            policy_raw = (repo_root / filename).read_text()
            policy_json = json.loads(policy_raw.replace("arn:aws:", f"arn:{cdk.Aws.PARTITION}:"))
            managed_policies[suffix] = iam.CfnManagedPolicy(
                self,
                f"EntHomeAccess{suffix}Policy",
                managed_policy_name=f"{_DEFAULTS['policy_name_prefix']}{suffix}",
                description=_DEFAULTS["policy_description"],
                path="/",
                policy_document=policy_json,
            )

        # Opt-in privilege-escalation guard, its own managed policy built from
        # EntHomeAccess.boundary-guard.json. Off unless permissions_boundary_arn is set. Every role
        # ent-platform creates falls under the e???????????????-* glob, so turn it on only once Ent
        # Home sends the same boundary ARN for the tenant. See the README.
        guards = []
        if permissions_boundary_arn:
            if not _BOUNDARY_ARN_RE.fullmatch(permissions_boundary_arn):
                raise ValueError(
                    f"permissions_boundary_arn must be an IAM policy ARN, got {permissions_boundary_arn!r}"
                )
            guard_raw = (
                (repo_root / "EntHomeAccess.boundary-guard.json")
                .read_text()
                .replace("arn:aws:", f"arn:{cdk.Aws.PARTITION}:")
                .replace("<PERMISSIONS_BOUNDARY_ARN>", permissions_boundary_arn)
            )
            guards.append(
                iam.CfnManagedPolicy(
                    self,
                    "EntHomeAccessBoundaryGuardPolicy",
                    managed_policy_name=f"{_DEFAULTS['policy_name_prefix']}BoundaryGuard",
                    description=_DEFAULTS["policy_description"],
                    path="/",
                    policy_document=json.loads(guard_raw),
                )
            )

        # Opt-in iam:ListRoles on *, for accounts Ent hosts: Ent Home lists the IAM Identity Center
        # roles under /aws-reserved/sso.amazonaws.com/ to give Ent's SSO Admin and Developer roles
        # EKS access. ListRoles cannot be scoped by resource, so customer-hosted installs leave it off.
        if sso_role_listing_enabled:
            guards.append(
                iam.CfnManagedPolicy(
                    self,
                    "EntHomeAccessSsoRoleListingPolicy",
                    managed_policy_name=f"{_DEFAULTS['policy_name_prefix']}SsoRoleListing",
                    description=_DEFAULTS["policy_description"],
                    path="/",
                    policy_document=json.loads((repo_root / "EntHomeAccess.sso-role-listing.json").read_text()),
                )
            )

        trust_raw = (repo_root / "role.json").read_text()
        # Python str.replace replaces all occurrences by default (no count arg)
        trust_json = json.loads(trust_raw.replace("<ENT_AWS_ACCOUNT_ARN>", ent_aws_account_arn))

        # Ties every taggable resource to the deploy-role release (version.txt, bumped by release-please).
        # Merged last so caller tags cannot override it. CloudFormation managed policies
        # do not support tags, so only the role carries it.
        version = (repo_root / "version.txt").read_text().strip()
        tags = [
            {"key": k, "value": v}
            for k, v in {**(ent_tags or {}), "ent:deploy-role-version": version}.items()
        ]

        role = iam.CfnRole(
            self,
            "EntDeployRole",
            role_name=role_name,
            path=role_path,
            description=role_description,
            assume_role_policy_document=trust_json,
            managed_policy_arns=[managed_policies[suffix].ref for _, suffix in _POLICY_FILES]
            + [g.ref for g in guards],
            tags=tags,
        )

        self.role_arn = role.attr_arn
        self.role_name_out = role.ref
        # Every policy attached to the role: the four functional ones, then the opt-in ones when on.
        self.policy_arns = [managed_policies[suffix].ref for _, suffix in _POLICY_FILES] + [
            g.ref for g in guards
        ]
        # Backward-compat single ARN: EntHomeAccessSecurity. Deprecated -- use policy_arns.
        self.policy_arn = managed_policies[_COMPAT_POLICY_SUFFIX].ref

        cdk.CfnOutput(self, "RoleArn", value=self.role_arn)
        cdk.CfnOutput(self, "RoleName", value=self.role_name_out)
        for filename, suffix in _POLICY_FILES:
            cdk.CfnOutput(self, f"PolicyArn{suffix}", value=managed_policies[suffix].ref)
        # Deprecated compat output, retained so existing references keep resolving.
        cdk.CfnOutput(self, "PolicyArn", value=self.policy_arn)
