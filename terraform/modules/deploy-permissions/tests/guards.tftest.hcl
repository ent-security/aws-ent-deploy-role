# Opt-in policies: the privilege-escalation guard and the IAM Identity Center role listing. Proves:
#   - off by default: no opt-in policy and no iam:ListRoles anywhere, so existing and customer-hosted
#     installs and the StackSet rollout see no change;
#   - the role listing renders exactly EntHomeAccess.sso-role-listing.json;
#   - the guard renders exactly EntHomeAccess.boundary-guard.json (the source the CDK and
#     Pulumi variants read), so the variants can't drift apart;
#   - each policy keeps its own policy_attachments key whichever opt-ins are on: a changed key replaces
#     the attachment, and the role loses that policy during the apply;
#   - bad input is rejected at plan time.
#
# Runs credential-free: same pattern as zerodiff.tftest.hcl.

provider "aws" {
  region                      = "us-east-1"
  access_key                  = "testonly"
  secret_key                  = "testonly"
  skip_credentials_validation = true
  skip_requesting_account_id  = true
  skip_metadata_api_check     = true
}

run "guards_off_by_default" {
  command = plan

  assert {
    condition     = output.boundary_guard_policy_json == null
    error_message = "No guard policy may exist unless permissions_boundary_arn is set."
  }

  assert {
    condition     = output.sso_role_listing_policy_json == null
    error_message = "No SsoRoleListing policy may exist unless sso_role_listing_enabled is true."
  }

  assert {
    condition     = alltrue([for p in values(output.policy_json_by_group) : !strcontains(p, "iam:ListRoles")])
    error_message = "iam:ListRoles belongs only in the opt-in SsoRoleListing policy, never in a functional policy."
  }

  assert {
    condition     = length(output.policy_arns) == 4
    error_message = "With the guard off the deploy role must get exactly the four functional policies."
  }

  assert {
    condition     = keys(output.policy_attachments) == ["0", "1", "2", "3"]
    error_message = "Attachment keys must be exactly 0, 1, 2, 3; a changed key replaces a live attachment."
  }
}

run "boundary_guard_matches_fragment" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary"
  }

  assert {
    condition = jsonencode(jsondecode(output.boundary_guard_policy_json)) == jsonencode(jsondecode(replace(
      file("${path.module}/../../../EntHomeAccess.boundary-guard.json"),
      "<PERMISSIONS_BOUNDARY_ARN>", "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary"
    )))
    error_message = "Rendered BoundaryGuard policy drifted from EntHomeAccess.boundary-guard.json. Update the module and the file in lockstep."
  }

  assert {
    condition     = length(output.policy_arns) == 5
    error_message = "permissions_boundary_arn must add exactly the BoundaryGuard policy."
  }

  assert {
    condition     = keys(output.policy_attachments) == ["0", "1", "2", "3", "4"]
    error_message = "Attachment keys must be exactly 0, 1, 2, 3, 4; a changed key replaces a live attachment."
  }
}

run "guard_appends_after_functional_policies" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary"
  }

  # The functional four keep their order and position; the guard only ever appends.
  assert {
    condition     = output.policy_names == ["EntHomeAccessCompute", "EntHomeAccessData", "EntHomeAccessSecurity", "EntHomeAccessPlatform"]
    error_message = "Turning the guard on must not change the four functional policies or their order."
  }
}

run "rejects_non_policy_boundary_arn" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::123456789012:role/NotAPolicy"
  }

  expect_failures = [var.permissions_boundary_arn]
}

run "sso_role_listing_matches_fragment" {
  command = plan

  variables {
    sso_role_listing_enabled = true
  }

  assert {
    condition     = jsonencode(jsondecode(output.sso_role_listing_policy_json)) == jsonencode(jsondecode(file("${path.module}/../../../EntHomeAccess.sso-role-listing.json")))
    error_message = "Rendered SsoRoleListing policy drifted from EntHomeAccess.sso-role-listing.json. Update the module and the file in lockstep."
  }

  assert {
    condition     = length(output.policy_arns) == 5 && output.boundary_guard_policy_json == null
    error_message = "sso_role_listing_enabled must add exactly the SsoRoleListing policy."
  }

  assert {
    condition     = keys(output.policy_attachments) == ["0", "1", "2", "3", "sso-role-listing"]
    error_message = "Attachment keys must be exactly 0, 1, 2, 3, sso-role-listing; a changed key replaces a live attachment."
  }
}

run "sso_role_listing_appends_after_guard" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary"
    sso_role_listing_enabled = true
  }

  assert {
    condition     = length(output.policy_arns) == 6
    error_message = "Both opt-ins on must give the four functional policies plus BoundaryGuard and SsoRoleListing."
  }

  assert {
    condition     = keys(output.policy_attachments) == ["0", "1", "2", "3", "4", "sso-role-listing"]
    error_message = "Attachment keys must be exactly 0, 1, 2, 3, 4, sso-role-listing; a changed key replaces a live attachment."
  }
}
