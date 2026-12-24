#!/usr/bin/env python3
"""Fail if either CloudFormation template's opt-in policies (EntDeployPolicyBoundaryGuard,
EntDeployPolicySsoRoleListing) drift from their JSON files (the source Terraform, CDK and Pulumi render)."""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ARN = "arn:aws:iam::123456789012:policy/Boundary"
POLICIES = {
    "EntDeployPolicyBoundaryGuard": "EntHomeAccess.boundary-guard.json",
    "EntDeployPolicySsoRoleListing": "EntHomeAccess.sso-role-listing.json",
}


class Loader(yaml.SafeLoader):
    pass


def construct_tag(loader, suffix, node):
    if isinstance(node, yaml.ScalarNode):
        value = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {"!" + suffix: value}


Loader.add_multi_constructor("!", construct_tag)


def resolve(v):
    # Only the intrinsics these policies use: !Sub with ${AWS::Partition}, and !Ref PermissionsBoundaryArn.
    if isinstance(v, dict) and "!Sub" in v:
        return v["!Sub"].replace("${AWS::Partition}", "aws")
    if isinstance(v, dict) and v.get("!Ref") == "PermissionsBoundaryArn":
        return ARN
    if isinstance(v, dict):
        return {k: resolve(x) for k, x in v.items()}
    if isinstance(v, list):
        return [resolve(x) for x in v]
    return v


failed = False
for name in ("template.yaml", "template-autocomplete.yaml"):
    template = yaml.load((ROOT / "cloudformation" / name).read_text(), Loader=Loader)
    for resource, source in POLICIES.items():
        want = json.loads((ROOT / source).read_text().replace("<PERMISSIONS_BOUNDARY_ARN>", ARN))
        got = resolve(template["Resources"][resource]["Properties"]["PolicyDocument"])
        if got != want:
            print(f"cloudformation/{name}: {resource} drifted from {source}")
            failed = True
        else:
            print(f"cloudformation/{name}: {resource} matches {source}")
sys.exit(1 if failed else 0)
