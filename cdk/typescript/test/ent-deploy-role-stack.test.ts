import * as fs from 'fs';
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import { Match, Template } from 'aws-cdk-lib/assertions';
import { EntDeployRoleStack, EntDeployRoleStackProps } from '../lib/ent-deploy-role-stack';

describe('EntDeployRoleStack', () => {
  const makeTemplate = (props: Partial<EntDeployRoleStackProps> = {}) => {
    const app = new cdk.App();
    const stack = new EntDeployRoleStack(app, 'TestStack', {
      entAwsAccountArn: 'arn:aws:iam::123456789012:root',
      ...props,
    });
    return Template.fromStack(stack);
  };

  test('creates the four functional managed policies', () => {
    const template = makeTemplate();
    // The permission set is split across four functional managed policies, all attached to the role.
    template.resourceCountIs('AWS::IAM::ManagedPolicy', 4);
    for (const name of [
      'EntHomeAccessCompute',
      'EntHomeAccessData',
      'EntHomeAccessSecurity',
      'EntHomeAccessPlatform',
    ]) {
      template.hasResourceProperties('AWS::IAM::ManagedPolicy', {
        ManagedPolicyName: name,
      });
    }
  });

  test('attaches all four managed policies to the role', () => {
    const template = makeTemplate();
    const policies = template.findResources('AWS::IAM::ManagedPolicy');
    const policyRefs = Object.keys(policies).map((logicalId) => ({ Ref: logicalId }));
    template.hasResourceProperties('AWS::IAM::Role', {
      ManagedPolicyArns: Match.arrayWith(policyRefs),
    });
  });

  test('creates a role with the default name HomeProdAssumeAdmin', () => {
    const template = makeTemplate();
    template.hasResourceProperties('AWS::IAM::Role', {
      RoleName: 'HomeProdAssumeAdmin',
    });
  });

  test('substitutes the configured account ARN into the trust policy', () => {
    const template = makeTemplate();
    template.hasResourceProperties('AWS::IAM::Role', {
      AssumeRolePolicyDocument: Match.objectLike({
        Statement: Match.arrayWith([
          Match.objectLike({
            Principal: { AWS: 'arn:aws:iam::123456789012:root' },
          }),
        ]),
      }),
    });
  });

  test('honors role_name override', () => {
    const template = makeTemplate({ roleName: 'CustomRoleName' });
    template.hasResourceProperties('AWS::IAM::Role', {
      RoleName: 'CustomRoleName',
    });
  });

  test('parameterizes policy ARNs by partition for GovCloud compatibility', () => {
    const template = makeTemplate();
    const json = JSON.stringify(template.toJSON());
    // Permission-policy ARNs must resolve the partition via the AWS::Partition
    // pseudo-param rather than hardcoding the commercial `aws` partition.
    expect(json).toContain('AWS::Partition');
    expect(json).not.toContain('arn:aws:athena');
  });

  test('attaches the boundary guard only when enabled', () => {
    const app = new cdk.App();
    const stack = new EntDeployRoleStack(app, 'GuardStack', {
      entAwsAccountArn: 'arn:aws:iam::123456789012:root',
      permissionsBoundaryArn: 'arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary',
    });
    const template = Template.fromStack(stack);
    template.resourceCountIs('AWS::IAM::ManagedPolicy', 5);
    const [roleProps] = Object.values(template.findResources('AWS::IAM::Role')).map((r: any) => r.Properties);
    expect(roleProps.ManagedPolicyArns).toHaveLength(5);
    const guardDoc = Object.values(template.findResources('AWS::IAM::ManagedPolicy'))
      .filter((p: any) => p.Properties.ManagedPolicyName === 'EntHomeAccessBoundaryGuard')
      .map((p: any) => JSON.stringify(p.Properties.PolicyDocument))
      .join('');
    expect(guardDoc).toContain('arn:aws:iam::123456789012:policy/CustomerWorkloadBoundary');
    expect(guardDoc).not.toContain('<');
  });

  test('grants no role listing by default', () => {
    const template = makeTemplate();
    expect(JSON.stringify(template.toJSON())).not.toContain('iam:ListRoles');
    const names = Object.values(template.findResources('AWS::IAM::ManagedPolicy')).map(
      (p: any) => p.Properties.ManagedPolicyName,
    );
    expect(names).not.toContain('EntHomeAccessSsoRoleListing');
  });

  test('attaches the SSO role-listing policy when enabled', () => {
    const template = makeTemplate({ ssoRoleListingEnabled: true });
    template.resourceCountIs('AWS::IAM::ManagedPolicy', 5);
    const [[logicalId, policy]] = Object.entries(template.findResources('AWS::IAM::ManagedPolicy')).filter(
      ([, p]: [string, any]) => p.Properties.ManagedPolicyName === 'EntHomeAccessSsoRoleListing',
    );
    const want = JSON.parse(
      fs.readFileSync(path.join(__dirname, '..', '..', '..', 'EntHomeAccess.sso-role-listing.json'), 'utf-8'),
    );
    expect(policy.Properties.PolicyDocument).toEqual(want);
    template.hasResourceProperties('AWS::IAM::Role', {
      ManagedPolicyArns: Match.arrayWith([{ Ref: logicalId }]),
    });
  });

  test('rejects a boundary ARN that is not a policy', () => {
    const app = new cdk.App();
    expect(
      () =>
        new EntDeployRoleStack(app, 'BadStack', {
          entAwsAccountArn: 'arn:aws:iam::123456789012:root',
          permissionsBoundaryArn: 'arn:aws:iam::123456789012:role/NotAPolicy',
        }),
    ).toThrow(/IAM policy ARN/);
  });
});
