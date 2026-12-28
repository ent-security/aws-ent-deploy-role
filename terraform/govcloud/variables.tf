variable "region" {
  description = "GovCloud region to deploy into. Selects the partition (us-gov-* → aws-us-gov)."
  type        = string
  default     = "us-gov-west-1"
}

variable "ca_certificate_pem" {
  description = "PEM-encoded Home environment CA root certificate the trust anchor anchors to (from W1)."
  type        = string
}

variable "environment" {
  description = "Home environment this tenant trusts (dev or prod). Names the trust anchor and profile."
  type        = string
}

variable "session_duration" {
  description = "Maximum session duration (seconds) for credentials issued through the profile."
  type        = number
  default     = 3600
}

variable "trusted_cert_cn" {
  description = "Optional defense-in-depth: pin the deployer certificate Subject CN in the role trust policy. Null disables the pin."
  type        = string
  default     = null
}

variable "role_name" {
  description = "Name of the GovCloud deploy role assumed via Roles Anywhere."
  type        = string
  default     = "HomeProdAssumeAdmin"
}

variable "role_path" {
  description = "Path of the deploy role."
  type        = string
  default     = "/"
}

variable "role_description" {
  description = "IAM Role description."
  type        = string
  default     = "Role that Ent Home assumes via IAM Roles Anywhere to deploy and manage resources in this GovCloud tenant."
}

variable "tags" {
  description = "A map of tags to add to the created resources."
  type        = map(string)
  default     = {}
}

variable "permissions_boundary_arn" {
  description = "Opt-in privilege-escalation guard. ARN of the permissions boundary every role the deploy role creates under role/e???????????????-* must carry. Empty (default) leaves the guard off. Set it only after Ent has set the same ARN on your tenant, or deploys are denied. See README: IAM privilege-escalation guard."
  type        = string
  default     = ""
}

variable "sso_role_listing_enabled" {
  description = "Opt-in. Lets the deploy role list IAM roles (iam:ListRoles cannot be scoped by resource), so Ent Home can find the IAM Identity Center roles under /aws-reserved/sso.amazonaws.com/ and give Ent's SSO Admin and Developer roles EKS access. Ent sets it for accounts it hosts. Leave it false in your own account."
  type        = bool
  default     = false
}
