package main

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"github.com/pulumi/pulumi-aws/sdk/v6/go/aws"
	"github.com/pulumi/pulumi-aws/sdk/v6/go/aws/iam"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

type deployed struct {
	Policies []*iam.Policy
	Role     *iam.Role
	Guards   []*iam.Policy
	// SsoRoleListing holds the opt-in SsoRoleListing policy when ssoRoleListingEnabled is set.
	SsoRoleListing []*iam.Policy
}

// policyArns lists every policy attached to the role: the four functional ones, then the guard and
// the SSO role listing when on.
func (d *deployed) policyArns() pulumi.StringArray {
	arns := make(pulumi.StringArray, 0, len(d.Policies)+len(d.Guards)+len(d.SsoRoleListing))
	for _, p := range append(append(append([]*iam.Policy{}, d.Policies...), d.Guards...), d.SsoRoleListing...) {
		arns = append(arns, p.Arn)
	}
	return arns
}

const (
	defaultEntAwsAccountArn = "arn:aws:iam::000000000000:root"
	defaultRoleName         = "HomeProdAssumeAdmin"
	defaultRolePath         = "/"
	defaultRoleDescription  = "Role that allows Ent Home to assume AdministratorAccess role"
	policyNamePrefix        = "EntHomeAccess"
	policyDescription       = "Custom policy for permissions needed by Ent Home to deploy and manage resources in customer accounts. This policy is attached to the role that Ent Home assumes when deploying resources in customer accounts."
	// Suffix of the functional policy whose ARN backs the deprecated single-ARN policyArn export.
	compatPolicySuffix = "Security"
)

// policyFile pairs an authoritative functional policy file with the suffix appended to
// policyNamePrefix to name its managed policy.
type policyFile struct {
	Filename string
	Suffix   string
}

// The permission set is split across four functional managed policies so each stays under AWS's
// 6144-character managed-policy limit. The policies are named policyNamePrefix+Suffix (default
// EntHomeAccess{Compute,Data,Security,Platform}). The union of the four is the complete permission
// set. Keep this in lockstep with the Terraform statement_group map and the files.
var policyFiles = []policyFile{
	{"EntHomeAccess.compute-network.json", "Compute"},
	{"EntHomeAccess.data-storage.json", "Data"},
	{"EntHomeAccess.identity-security.json", "Security"},
	{"EntHomeAccess.observability-platform.json", "Platform"},
}

func readRepoFile(name string) (string, error) {
	// Resolve repo root: pulumi/go/ -> pulumi/ -> repo root
	exe, err := os.Getwd()
	if err != nil {
		return "", err
	}
	repoRoot := filepath.Join(exe, "..", "..")
	data, err := os.ReadFile(filepath.Join(repoRoot, name))
	if err != nil {
		return "", err
	}
	return string(data), nil
}

// boundaryGuardPolicy renders the opt-in privilege-escalation guard from
// EntHomeAccess.boundary-guard.json, or returns "" when boundaryArn is empty. Every role
// ent-platform creates falls under the e???????????????-* glob, so turn it on only once Ent Home
// sends the same boundary ARN for the tenant. See the README.
// Same check as the Terraform variable's validation and the CloudFormation AllowedPattern.
var boundaryArnRe = regexp.MustCompile(`^arn:aws[a-z-]*:iam::[0-9]{12}:policy/.+$`)

func boundaryGuardPolicy(partition, boundaryArn string) (string, error) {
	if boundaryArn == "" {
		return "", nil
	}
	if !boundaryArnRe.MatchString(boundaryArn) {
		return "", fmt.Errorf("permissionsBoundaryArn must be an IAM policy ARN, got %q", boundaryArn)
	}
	raw, err := readRepoFile("EntHomeAccess.boundary-guard.json")
	if err != nil {
		return "", err
	}
	raw = strings.ReplaceAll(raw, "arn:aws:", "arn:"+partition+":")
	return strings.ReplaceAll(raw, "<PERMISSIONS_BOUNDARY_ARN>", boundaryArn), nil
}

func deploy(
	ctx *pulumi.Context,
	entAwsAccountArn string,
	roleName string,
	rolePath string,
	roleDescription string,
	tags map[string]string,
	permissionsBoundaryArn string,
	ssoRoleListingEnabled bool,
) (*deployed, error) {
	// The functional policy files hold the canonical (commercial) `arn:aws:` ARNs. Rewrite the
	// partition to the one we're deploying into so the policies work in commercial and GovCloud
	// (aws-us-gov) alike. Each file becomes its own managed policy, mirroring the Terraform module.
	part, err := aws.GetPartition(ctx, nil)
	if err != nil {
		return nil, err
	}

	// Ties every taggable resource to the deploy-role release (version.txt, bumped by release-please).
	// Merged last so caller tags cannot override it.
	version, err := readRepoFile("version.txt")
	if err != nil {
		return nil, err
	}
	pulumiTags := pulumi.StringMap{}
	for k, v := range tags {
		pulumiTags[k] = pulumi.String(v)
	}
	pulumiTags["ent:deploy-role-version"] = pulumi.String(strings.TrimSpace(version))

	policies := make([]*iam.Policy, 0, len(policyFiles))
	for _, pf := range policyFiles {
		policyJSON, err := readRepoFile(pf.Filename)
		if err != nil {
			return nil, err
		}
		policyJSON = strings.ReplaceAll(policyJSON, "arn:aws:", "arn:"+part.Partition+":")
		policy, err := iam.NewPolicy(ctx, "EntHomeAccess"+pf.Suffix, &iam.PolicyArgs{
			Name:        pulumi.String(policyNamePrefix + pf.Suffix),
			Description: pulumi.String(policyDescription),
			Path:        pulumi.String("/"),
			Policy:      pulumi.String(policyJSON),
			Tags:        pulumiTags,
		})
		if err != nil {
			return nil, err
		}
		policies = append(policies, policy)
	}

	guardJSON, err := boundaryGuardPolicy(part.Partition, permissionsBoundaryArn)
	if err != nil {
		return nil, err
	}
	guards := []*iam.Policy{}
	if guardJSON != "" {
		guard, err := iam.NewPolicy(ctx, "EntHomeAccessBoundaryGuard", &iam.PolicyArgs{
			Name:        pulumi.String(policyNamePrefix + "BoundaryGuard"),
			Description: pulumi.String(policyDescription),
			Path:        pulumi.String("/"),
			Policy:      pulumi.String(guardJSON),
			Tags:        pulumiTags,
		})
		if err != nil {
			return nil, err
		}
		guards = append(guards, guard)
	}

	// Opt-in iam:ListRoles on *, for accounts Ent hosts: Ent Home lists the IAM Identity Center
	// roles under /aws-reserved/sso.amazonaws.com/ to give Ent's SSO Admin and Developer roles EKS
	// access. ListRoles cannot be scoped by resource, so customer-hosted installs leave it off.
	ssoRoleListing := []*iam.Policy{}
	if ssoRoleListingEnabled {
		listingJSON, err := readRepoFile("EntHomeAccess.sso-role-listing.json")
		if err != nil {
			return nil, err
		}
		listing, err := iam.NewPolicy(ctx, "EntHomeAccessSsoRoleListing", &iam.PolicyArgs{
			Name:        pulumi.String(policyNamePrefix + "SsoRoleListing"),
			Description: pulumi.String(policyDescription),
			Path:        pulumi.String("/"),
			Policy:      pulumi.String(listingJSON),
			Tags:        pulumiTags,
		})
		if err != nil {
			return nil, err
		}
		ssoRoleListing = append(ssoRoleListing, listing)
	}

	trustRaw, err := readRepoFile("role.json")
	if err != nil {
		return nil, err
	}
	trustJSON := strings.ReplaceAll(trustRaw, "<ENT_AWS_ACCOUNT_ARN>", entAwsAccountArn)

	role, err := iam.NewRole(ctx, "EntDeployRole", &iam.RoleArgs{
		Name:             pulumi.String(roleName),
		Path:             pulumi.String(rolePath),
		Description:      pulumi.String(roleDescription),
		AssumeRolePolicy: pulumi.String(trustJSON),
		Tags:             pulumiTags,
	})
	if err != nil {
		return nil, err
	}

	// One attachment per functional policy.
	for i, policy := range policies {
		_, err = iam.NewRolePolicyAttachment(ctx, "EntDeployRoleAttachment"+policyFiles[i].Suffix, &iam.RolePolicyAttachmentArgs{
			Role:      role.Name,
			PolicyArn: policy.Arn,
		})
		if err != nil {
			return nil, err
		}
	}

	for _, guard := range guards {
		_, err = iam.NewRolePolicyAttachment(ctx, "EntDeployRoleAttachmentBoundaryGuard", &iam.RolePolicyAttachmentArgs{
			Role:      role.Name,
			PolicyArn: guard.Arn,
		})
		if err != nil {
			return nil, err
		}
	}

	for _, listing := range ssoRoleListing {
		_, err = iam.NewRolePolicyAttachment(ctx, "EntDeployRoleAttachmentSsoRoleListing", &iam.RolePolicyAttachmentArgs{
			Role:      role.Name,
			PolicyArn: listing.Arn,
		})
		if err != nil {
			return nil, err
		}
	}

	return &deployed{Policies: policies, Role: role, Guards: guards, SsoRoleListing: ssoRoleListing}, nil
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "ent-deploy-role")

		entAwsAccountArn := cfg.Get("entAwsAccountArn")
		if entAwsAccountArn == "" {
			entAwsAccountArn = defaultEntAwsAccountArn
		}
		roleName := cfg.Get("roleName")
		if roleName == "" {
			roleName = defaultRoleName
		}
		rolePath := cfg.Get("rolePath")
		if rolePath == "" {
			rolePath = defaultRolePath
		}
		roleDescription := cfg.Get("roleDescription")
		if roleDescription == "" {
			roleDescription = defaultRoleDescription
		}
		tags := map[string]string{}
		_ = cfg.TryObject("tags", &tags)

		result, err := deploy(ctx, entAwsAccountArn, roleName, rolePath, roleDescription, tags,
			cfg.Get("permissionsBoundaryArn"), cfg.GetBool("ssoRoleListingEnabled"))
		if err != nil {
			return err
		}

		ctx.Export("roleArn", result.Role.Arn)
		ctx.Export("roleName", result.Role.Name)

		ctx.Export("policyArns", result.policyArns().ToStringArrayOutput())

		// Backward-compat single ARN: EntHomeAccessSecurity. Deprecated -- use policyArns.
		for i, pf := range policyFiles {
			if pf.Suffix == compatPolicySuffix {
				ctx.Export("policyArn", result.Policies[i].Arn)
			}
		}
		return nil
	})
}
