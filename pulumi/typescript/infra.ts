import * as fs from 'fs';
import * as path from 'path';
import * as pulumi from '@pulumi/pulumi';
import * as aws from '@pulumi/aws';

const config = new pulumi.Config();

const entAwsAccountArn =
  config.get('entAwsAccountArn') ?? 'arn:aws:iam::051759900972:role/prod-uswest1-eks-pi-1-20251203221124633900000005';
const roleName = config.get('roleName') ?? 'HomeProdAssumeAdmin';
const rolePath = config.get('rolePath') ?? '/';
const roleDescription =
  config.get('roleDescription') ??
  'Role that allows Ent Home to assume AdministratorAccess role';
const permissionsBoundaryArn = config.get('permissionsBoundaryArn') ?? '';
const ssoRoleListingEnabled = config.getBoolean('ssoRoleListingEnabled') ?? false;

const policyNamePrefix = 'EntHomeAccess';
const policyDescription =
  'Custom policy for permissions needed by Ent Home to deploy and manage resources in customer accounts. This policy is attached to the role that Ent Home assumes when deploying resources in customer accounts.';

// The permission set is split across four functional managed policies so each stays under AWS's
// 6144-character managed-policy limit. Each entry is [authoritative file, name suffix]; the policy
// is named `${prefix}${suffix}` (EntHomeAccess{Compute,Data,Security,Platform}). The union of the
// four is the complete permission set. Keep this in lockstep with the Terraform
// statement_group map and the files.
const POLICY_FILES: ReadonlyArray<readonly [string, string]> = [
  ['EntHomeAccess.compute-network.json', 'Compute'],
  ['EntHomeAccess.data-storage.json', 'Data'],
  ['EntHomeAccess.identity-security.json', 'Security'],
  ['EntHomeAccess.observability-platform.json', 'Platform'],
];
// Suffix of the functional policy whose ARN backs the deprecated single-ARN `policyArn` export.
const COMPAT_POLICY_SUFFIX = 'Security';

// Resolve repo root: pulumi/typescript/ -> pulumi/ -> repo root
const repoRoot = path.resolve(__dirname, '..', '..');
// Ties every taggable resource to the deploy-role release (version.txt, bumped by release-please).
// Merged last so caller tags cannot override it.
const tags: Record<string, string> = {
  ...config.getObject<Record<string, string>>('tags'),
  'ent:deploy-role-version': fs.readFileSync(path.join(repoRoot, 'version.txt'), 'utf-8').trim(),
};
const partition = aws.getPartitionOutput().partition;
const trustJson = fs
  .readFileSync(path.join(repoRoot, 'role.json'), 'utf-8')
  .replaceAll('<ENT_AWS_ACCOUNT_ARN>', entAwsAccountArn);

// The functional policy files hold the canonical (commercial) `arn:aws:` ARNs. Rewrite the
// partition to the one we're deploying into so the policies work in commercial and GovCloud
// (aws-us-gov) alike. Each file becomes its own managed policy, mirroring the Terraform module.
export const policies = POLICY_FILES.map(([filename, suffix]) => {
  const policyRaw = fs.readFileSync(path.join(repoRoot, filename), 'utf-8');
  const policyJson = partition.apply((p) => policyRaw.replaceAll('arn:aws:', `arn:${p}:`));
  return new aws.iam.Policy(`EntHomeAccess${suffix}`, {
    name: `${policyNamePrefix}${suffix}`,
    description: policyDescription,
    path: '/',
    policy: policyJson,
    tags,
  });
});

/**
 * Opt-in privilege-escalation guard: the BoundaryGuard policy JSON rendered from
 * EntHomeAccess.boundary-guard.json, or undefined when boundaryArn is empty. Every role ent-platform
 * creates falls under the e???????????????-* glob, so turn it on only once Ent Home sends the same
 * boundary ARN for the tenant. See the README.
 */
export function boundaryGuardPolicy(p: string, boundaryArn: string): string | undefined {
  if (!boundaryArn) {
    return undefined;
  }
  // Same check as the Terraform variable's validation and the CloudFormation AllowedPattern.
  if (!/^arn:aws[a-z-]*:iam::[0-9]{12}:policy\/.+$/.test(boundaryArn)) {
    throw new Error(`permissionsBoundaryArn must be an IAM policy ARN, got '${boundaryArn}'`);
  }
  return fs
    .readFileSync(path.join(repoRoot, 'EntHomeAccess.boundary-guard.json'), 'utf-8')
    .replaceAll('arn:aws:', `arn:${p}:`)
    .replaceAll('<PERMISSIONS_BOUNDARY_ARN>', boundaryArn);
}

export const guards = permissionsBoundaryArn
  ? [
      new aws.iam.Policy('EntHomeAccessBoundaryGuard', {
        name: `${policyNamePrefix}BoundaryGuard`,
        description: policyDescription,
        path: '/',
        policy: partition.apply((p) => boundaryGuardPolicy(p, permissionsBoundaryArn)!),
        tags,
      }),
    ]
  : [];

// Opt-in iam:ListRoles on *, for accounts Ent hosts: Ent Home lists the IAM Identity Center roles
// under /aws-reserved/sso.amazonaws.com/ to give Ent's SSO Admin and Developer roles EKS access.
// ListRoles cannot be scoped by resource, so customer-hosted installs leave it off.
export const ssoRoleListing = ssoRoleListingEnabled
  ? [
      new aws.iam.Policy('EntHomeAccessSsoRoleListing', {
        name: `${policyNamePrefix}SsoRoleListing`,
        description: policyDescription,
        path: '/',
        policy: fs.readFileSync(path.join(repoRoot, 'EntHomeAccess.sso-role-listing.json'), 'utf-8'),
        tags,
      }),
    ]
  : [];

export const role = new aws.iam.Role('EntDeployRole', {
  name: roleName,
  path: rolePath,
  description: roleDescription,
  assumeRolePolicy: trustJson,
  tags,
});

// One attachment per functional policy.
export const attachments = policies.map(
  (policy, i) =>
    new aws.iam.RolePolicyAttachment(`EntDeployRoleAttachment${POLICY_FILES[i][1]}`, {
      role: role.name,
      policyArn: policy.arn,
    }),
).concat(
  guards.map(
    (guard) =>
      new aws.iam.RolePolicyAttachment('EntDeployRoleAttachmentBoundaryGuard', {
        role: role.name,
        policyArn: guard.arn,
      }),
  ),
  ssoRoleListing.map(
    (listing) =>
      new aws.iam.RolePolicyAttachment('EntDeployRoleAttachmentSsoRoleListing', {
        role: role.name,
        policyArn: listing.arn,
      }),
  ),
);

export const roleArn = role.arn;
// Every policy attached to the role: the four functional ones, then the guard and the SSO role
// listing when on.
export const policyArns = [...policies, ...guards, ...ssoRoleListing].map((p) => p.arn);
// Backward-compat single ARN: EntHomeAccessSecurity. Deprecated — use policyArns.
export const policyArn = policies[POLICY_FILES.findIndex(([, s]) => s === COMPAT_POLICY_SUFFIX)].arn;
