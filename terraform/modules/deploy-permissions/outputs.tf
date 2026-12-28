# The real output: ARNs of every managed policy the deploy role needs. The four functional policies
# come first, sorted by map key (compute-network, data-storage, identity-security,
# observability-platform), then the opt-in BoundaryGuard and SsoRoleListing when on. A policy's
# position depends on which opt-ins are on; to attach them, use policy_attachments.
output "policy_arns" {
  value = concat(
    [for k in sort(keys(aws_iam_policy.this)) : aws_iam_policy.this[k].arn],
    aws_iam_policy.boundary_guard[*].arn,
    aws_iam_policy.sso_role_listing[*].arn,
  )
  description = "ARNs of the four functional permission policies (Compute, Data, Security, Platform), followed by the BoundaryGuard policy when permissions_boundary_arn is set and the SsoRoleListing policy when sso_role_listing_enabled is true. Attach every entry to the deploy role."
}

# The same policies keyed for the trust modules' attachments. Each policy keeps its key whichever
# opt-ins are on, so switching one never replaces another's attachment. "0" to "4" are the list
# indexes earlier releases used as keys; changing them would replace attachments in existing state.
output "policy_attachments" {
  value = merge(
    { for idx, k in sort(keys(aws_iam_policy.this)) : tostring(idx) => aws_iam_policy.this[k].arn },
    { for p in aws_iam_policy.boundary_guard : "4" => p.arn },
    { for p in aws_iam_policy.sso_role_listing : "sso-role-listing" => p.arn },
  )
  description = "Map of stable attachment key -> policy ARN, covering the same policies as policy_arns. Attach every entry to the deploy role."
}

# Backward-compat single ARN. The pre-split module exposed one policy_arn; consumers and the
# CDK/Pulumi single-ARN exports still reference it. Points at the Identity & Security policy
# (EntHomeAccessSecurity) as a stable representative. DEPRECATED: a single ARN no longer covers the
# whole permission set — use policy_arns. Retained so existing references keep resolving.
output "policy_arn" {
  value       = aws_iam_policy.this["identity-security"].arn
  description = "DEPRECATED compat alias: ARN of one functional policy (EntHomeAccessSecurity). The full permission set now spans four policies — use policy_arns. Kept so pre-split single-ARN consumers keep resolving."
}

output "policy_names" {
  value       = [for k in sort(keys(aws_iam_policy.this)) : aws_iam_policy.this[k].name]
  description = "Names of the four functional permission policies."
}

# Rendered policy JSON keyed by functional domain. Exposed so the zero-diff test can assert each
# rendered policy == its EntHomeAccess.<domain>.json file.
output "policy_json_by_group" {
  value       = { for k, p in aws_iam_policy.this : k => p.policy }
  description = "Map of functional domain -> rendered policy JSON. Used by the zero-diff test to assert each rendered policy matches its per-domain file."
}

# Rendered guard policy JSON (null when the guard is off). Used by tests/guards.tftest.hcl to assert
# it matches EntHomeAccess.boundary-guard.json.
output "boundary_guard_policy_json" {
  value       = one(aws_iam_policy.boundary_guard[*].policy)
  description = "Rendered JSON of the BoundaryGuard policy, or null when permissions_boundary_arn is empty."
}

# Rendered SSO role-listing policy JSON (null when off). Used by tests/guards.tftest.hcl to assert it
# matches EntHomeAccess.sso-role-listing.json.
output "sso_role_listing_policy_json" {
  value       = one(aws_iam_policy.sso_role_listing[*].policy)
  description = "Rendered JSON of the SsoRoleListing policy, or null when sso_role_listing_enabled is false."
}
