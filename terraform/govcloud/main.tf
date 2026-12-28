# GovCloud-partition deploy role. A tenant runs this root in their own GovCloud account during
# onboarding (design Phase 1). It composes the shared permission policy (GovCloud-pruned) with the
# Roles Anywhere trust, and emits the three ARNs that get registered in the tenant's
# cloudProviderDetails back in Home.
#
# Applied directly (not consumed as a child module like commercial/), so it configures the AWS
# provider. The region selects the partition: us-gov-* → aws-us-gov, which the shared policy reads
# from data.aws_partition.current to render arn:aws-us-gov:* ARNs.

provider "aws" {
  region = var.region
}

# Every resource carries the release it came from, so Ent Home can read which deploy-role version a
# tenant runs (iam:GetRole returns tags). Applied last so a caller's tags cannot override it.
# version.txt is bumped by release-please on each release.
locals {
  tags = merge(var.tags, { "ent:deploy-role-version" = trimspace(file("${path.module}/../../version.txt")) })
}

module "deploy_permissions" {
  source = "../modules/deploy-permissions"

  tags = local.tags
  # Services absent from GovCloud (billing/Data Exports live in the linked commercial account).
  # The full unavailable-list is discovered during validation (design W4) — add Sids here as
  # GovCloud apply surfaces them. The WAFv2 global (CloudFront) ARN is dropped automatically by
  # the module's partition check; everything else (incl. Bedrock, Route 53) exists in GovCloud.
  excluded_statement_sids = [
    "CostAndUsageReportAccess",
    "BCMDataExportsAccess",
    # Bedrock model activation only runs on commercial tenants.
    "BedrockModelActivationAccess",
    "BedrockModelSubscribeAccess",
    "BedrockModelViewSubscriptionsAccess",
  ]

  permissions_boundary_arn = var.permissions_boundary_arn
  sso_role_listing_enabled = var.sso_role_listing_enabled
}

module "govcloud_rolesanywhere" {
  source = "../modules/govcloud-rolesanywhere"

  ca_certificate_pem = var.ca_certificate_pem
  environment        = var.environment
  session_duration   = var.session_duration
  trusted_cert_cn    = var.trusted_cert_cn
  role_name          = var.role_name
  role_path          = var.role_path
  role_description   = var.role_description
  tags               = local.tags

  policy_attachments = module.deploy_permissions.policy_attachments
}
