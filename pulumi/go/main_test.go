package main

import (
	"encoding/json"
	"strings"
	"sync"
	"testing"

	"github.com/pulumi/pulumi/sdk/v3/go/common/resource"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/stretchr/testify/assert"
)

type mocks int

func (mocks) NewResource(args pulumi.MockResourceArgs) (string, resource.PropertyMap, error) {
	outputs := args.Inputs.Copy()
	outputs["arn"] = resource.NewStringProperty("arn:aws:iam::123456789012:" + args.TypeToken + "/" + args.Name)
	return args.Name + "_id", outputs, nil
}

func (mocks) Call(args pulumi.MockCallArgs) (resource.PropertyMap, error) {
	// aws.GetPartition() — return a non-commercial partition so the test proves
	// the policy ARNs are rewritten dynamically rather than left as `aws`.
	return resource.NewPropertyMapFromMap(map[string]interface{}{
		"partition": "aws-us-gov",
	}), nil
}

func TestEntDeployRole(t *testing.T) {
	err := pulumi.RunErr(func(ctx *pulumi.Context) error {
		cfg := map[string]string{
			"ent-deploy-role:entAwsAccountArn": "arn:aws:iam::123456789012:root",
		}
		cfgJSON, _ := json.Marshal(cfg)
		ctx.Log.Debug("config: "+string(cfgJSON), nil)

		resources, err := deploy(ctx, "arn:aws:iam::123456789012:root", "HomeProdAssumeAdmin", "/", "desc", map[string]string{}, "", false)
		if err != nil {
			return err
		}

		// The permission set is split across four functional managed policies, all attached to the role.
		assert.Equal(t, 4, len(resources.Policies))

		var wg sync.WaitGroup
		wg.Add(4)

		// Assert the four functional policy names (order-independent).
		policyNames := make([]interface{}, 0, len(resources.Policies))
		for _, p := range resources.Policies {
			policyNames = append(policyNames, p.Name)
		}
		pulumi.All(policyNames...).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			got := make([]string, 0, len(v))
			for _, n := range v {
				got = append(got, n.(string))
			}
			assert.ElementsMatch(t, []string{
				"EntHomeAccessCompute",
				"EntHomeAccessData",
				"EntHomeAccessSecurity",
				"EntHomeAccessPlatform",
			}, got)
			return nil
		})

		pulumi.All(resources.Role.Name).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			assert.Equal(t, "HomeProdAssumeAdmin", v[0].(string))
			return nil
		})

		pulumi.All(resources.Role.AssumeRolePolicy).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			assert.True(t, strings.Contains(v[0].(string), "arn:aws:iam::123456789012:root"))
			return nil
		})

		// The S3 statement lives in the Data & Storage functional policy (index 1). Assert its ARNs
		// are rewritten to the deploy partition rather than left as the commercial `aws` partition.
		pulumi.All(resources.Policies[1].Policy).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			assert.Contains(t, v[0].(string), "arn:aws-us-gov:s3:::")
			return nil
		})

		wg.Wait()
		return nil
	}, pulumi.WithMocks("project", "stack", mocks(0)))

	assert.NoError(t, err)
}

// recordingMocks records the policy ARN of every RolePolicyAttachment registered, so tests can assert
// what was actually attached rather than only what deploy returns.
type recordingMocks struct {
	mocks
	mu       sync.Mutex
	attached []string
}

func (m *recordingMocks) NewResource(args pulumi.MockResourceArgs) (string, resource.PropertyMap, error) {
	if args.TypeToken == "aws:iam/rolePolicyAttachment:RolePolicyAttachment" {
		m.mu.Lock()
		m.attached = append(m.attached, args.Inputs["policyArn"].StringValue())
		m.mu.Unlock()
	}
	return m.mocks.NewResource(args)
}

func TestBoundaryGuardOnCreatesAttachesAndLists(t *testing.T) {
	const boundaryArn = "arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary"
	m := &recordingMocks{}
	var guardArn string
	var functionalArns []string

	err := pulumi.RunErr(func(ctx *pulumi.Context) error {
		resources, err := deploy(ctx, "arn:aws:iam::123456789012:root", "HomeProdAssumeAdmin", "/", "desc", map[string]string{}, boundaryArn, false)
		if err != nil {
			return err
		}
		if !assert.Len(t, resources.Guards, 1) {
			return nil
		}

		var wg sync.WaitGroup
		wg.Add(1)
		all := []interface{}{resources.Guards[0].Arn, resources.Guards[0].Policy, resources.policyArns().ToStringArrayOutput()}
		for _, p := range resources.Policies {
			all = append(all, p.Arn)
		}
		pulumi.All(all...).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			guardArn = v[0].(string)
			assert.Contains(t, v[1].(string), boundaryArn)
			for _, a := range v[3:] {
				functionalArns = append(functionalArns, a.(string))
			}
			assert.Equal(t, append(append([]string{}, functionalArns...), guardArn), v[2].([]string))
			return nil
		})
		wg.Wait()
		return nil
	}, pulumi.WithMocks("project", "stack", m))
	assert.NoError(t, err)

	// RunErr returns once every resource has registered, so the recorded attachments are complete.
	assert.ElementsMatch(t, append(functionalArns, guardArn), m.attached)
}

func TestBoundaryGuardOffByDefault(t *testing.T) {
	guard, err := boundaryGuardPolicy("aws", "")
	assert.NoError(t, err)
	assert.Empty(t, guard)
}

func TestBoundaryGuardRendersFragment(t *testing.T) {
	guard, err := boundaryGuardPolicy("aws-us-gov", "arn:aws-us-gov:iam::123456789012:policy/CustomerWorkloadBoundary")
	assert.NoError(t, err)

	var doc struct {
		Statement []struct {
			Resource  interface{}
			Condition map[string]map[string]string
		}
	}
	assert.NoError(t, json.Unmarshal([]byte(guard), &doc))
	assert.Equal(t, "arn:aws-us-gov:iam::*:role/e???????????????-*", doc.Statement[0].Resource)
	assert.Equal(t, "arn:aws-us-gov:iam::123456789012:policy/CustomerWorkloadBoundary",
		doc.Statement[0].Condition["StringNotEquals"]["iam:PermissionsBoundary"])
	assert.NotContains(t, guard, "<")
}

func TestBoundaryGuardRejectsNonPolicyArn(t *testing.T) {
	_, err := boundaryGuardPolicy("aws", "arn:aws:iam::123456789012:role/NotAPolicy")
	assert.Error(t, err)
}

func TestSsoRoleListingOffByDefault(t *testing.T) {
	m := &recordingMocks{}
	var all []string
	err := pulumi.RunErr(func(ctx *pulumi.Context) error {
		resources, err := deploy(ctx, "arn:aws:iam::123456789012:root", "HomeProdAssumeAdmin", "/", "desc", map[string]string{}, "", false)
		if err != nil {
			return err
		}
		assert.Empty(t, resources.SsoRoleListing)
		docs := []interface{}{}
		for _, p := range resources.Policies {
			docs = append(docs, p.Policy)
		}
		var wg sync.WaitGroup
		wg.Add(1)
		pulumi.All(docs...).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			for _, d := range v {
				all = append(all, d.(string))
			}
			return nil
		})
		wg.Wait()
		return nil
	}, pulumi.WithMocks("project", "stack", m))
	assert.NoError(t, err)
	assert.NotContains(t, strings.Join(all, ""), "iam:ListRoles")
	assert.Len(t, m.attached, 4)
}

func TestSsoRoleListingOnCreatesAttachesAndLists(t *testing.T) {
	want, err := readRepoFile("EntHomeAccess.sso-role-listing.json")
	assert.NoError(t, err)
	m := &recordingMocks{}
	var listingArn string
	var functionalArns []string

	err = pulumi.RunErr(func(ctx *pulumi.Context) error {
		resources, err := deploy(ctx, "arn:aws:iam::123456789012:root", "HomeProdAssumeAdmin", "/", "desc", map[string]string{}, "", true)
		if err != nil {
			return err
		}
		if !assert.Len(t, resources.SsoRoleListing, 1) {
			return nil
		}

		var wg sync.WaitGroup
		wg.Add(1)
		all := []interface{}{resources.SsoRoleListing[0].Arn, resources.SsoRoleListing[0].Policy, resources.policyArns().ToStringArrayOutput()}
		for _, p := range resources.Policies {
			all = append(all, p.Arn)
		}
		pulumi.All(all...).ApplyT(func(v []interface{}) error {
			defer wg.Done()
			listingArn = v[0].(string)
			assert.JSONEq(t, want, v[1].(string))
			for _, a := range v[3:] {
				functionalArns = append(functionalArns, a.(string))
			}
			assert.Equal(t, append(append([]string{}, functionalArns...), listingArn), v[2].([]string))
			return nil
		})
		wg.Wait()
		return nil
	}, pulumi.WithMocks("project", "stack", m))
	assert.NoError(t, err)

	assert.ElementsMatch(t, append(functionalArns, listingArn), m.attached)
}
