variable "ent_aws_account_arn" {
  type        = string
  default     = "arn:aws:iam::051759900972:role/prod-uswest1-eks-pi-1-20251203221124633900000005"
  description = "Ent's AWS account ARN"
}

variable "role_sts_external_id" {
  type        = string
  default     = ""
  description = "STS ExternalId condition value. When set, Ent Home must supply this value in its AssumeRole call. Empty string means no ExternalId constraint (not recommended for production)."
}

variable "role_name" {
  description = "IAM role name"
  type        = string
  default     = "HomeProdAssumeAdmin"
}

variable "role_path" {
  description = "Path of IAM role (we currently do not support a path other than '/')"
  type        = string
  default     = "/"
}

variable "role_description" {
  description = "IAM Role description"
  type        = string
  default     = "Role that allows Ent Home to assume AdministratorAccess role"
}

variable "tags" {
  description = "A map of tags to add to IAM role resources"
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
