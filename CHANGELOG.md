# Changelog

## [1.7.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.6.0...v1.7.0) (2026-12-29)


### Features

* **cloudformation:** GovCloud Roles Anywhere trust in template-autocomplete (PLA-14988) ([#54](https://github.com/ent-security/aws-ent-deploy-role/issues/54)) ([62f36f7](https://github.com/ent-security/aws-ent-deploy-role/commit/62f36f70eccd5380808f5c5247bd6358c19b5da3))

## [1.6.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.5.0...v1.6.0) (2026-12-28)


### Features

* **policy:** add an opt-in grant to list IAM Identity Center roles for SSO EKS access (PLA-9525) ([#51](https://github.com/ent-security/aws-ent-deploy-role/issues/51)) ([71fbebc](https://github.com/ent-security/aws-ent-deploy-role/commit/71fbebc9ea55da37c2152fab36a2dad07fc601cf))

## [1.5.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.4.0...v1.5.0) (2026-12-22)


### Features

* **policy:** grant read-only CloudWatch metric reads so Home can read S3 bucket sizes (PLA-13846) ([#44](https://github.com/ent-security/aws-ent-deploy-role/issues/44)) ([d2c7971](https://github.com/ent-security/aws-ent-deploy-role/commit/d2c7971f1091cd83ca7af696ae78fcbac3c9992b))

## [1.4.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.3.0...v1.4.0) (2026-12-18)


### Features

* let the deploy role manage the tenant's CloudTrail trail and sign-in function (PLA-14400) ([#47](https://github.com/ent-security/aws-ent-deploy-role/issues/47)) ([e954702](https://github.com/ent-security/aws-ent-deploy-role/commit/e95470289b6bddb559782c9df2115722dcd10cb8))

## [1.3.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.2.0...v1.3.0) (2026-12-17)


### Features

* let the deploy role modify a shared cell's per-tenant Redis users (PLA-14433) ([#48](https://github.com/ent-security/aws-ent-deploy-role/issues/48)) ([0e5169f](https://github.com/ent-security/aws-ent-deploy-role/commit/0e5169fbcde1a3ae61792bd9f2b5c149e83abb5b))

## [1.2.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.1.0...v1.2.0) (2026-12-17)


### Features

* let the deploy role activate Bedrock Luna and Haiku 5.5 (PLA-14353) ([#45](https://github.com/ent-security/aws-ent-deploy-role/issues/45)) ([1ba56f9](https://github.com/ent-security/aws-ent-deploy-role/commit/1ba56f955aaed0e5f8b7e7b42718e9f331c059c8))

## [1.1.0](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.6...v1.1.0) (2026-12-01)


### Features

* tag every deploy-role resource with ent:deploy-role-version ([#41](https://github.com/ent-security/aws-ent-deploy-role/issues/41)) ([f3d25b1](https://github.com/ent-security/aws-ent-deploy-role/commit/f3d25b1d37b64a05c4098d14aa4bb0fce2cedc9c))

## [1.0.6](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.5...v1.0.6) (2026-11-17)


### Bug Fixes

* grant deploy role AWS Backup read access so the decommission residue check can skip service-managed backups ([#39](https://github.com/ent-security/aws-ent-deploy-role/issues/39)) ([39b104b](https://github.com/ent-security/aws-ent-deploy-role/commit/39b104bc56b14a6672e390b92aa60a69f64e7405))
* opt-in permissions-boundary guard for deploy role privesc gap (PLA-6063) ([#27](https://github.com/ent-security/aws-ent-deploy-role/issues/27)) ([73c202d](https://github.com/ent-security/aws-ent-deploy-role/commit/73c202da09efd0205f6e20ad66188caee9fba3c3))

## [1.0.5](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.4...v1.0.5) (2026-11-13)


### Bug Fixes

* grant deploy role RDS snapshot access so SOFT decommission can keep a final snapshot ([#36](https://github.com/ent-security/aws-ent-deploy-role/issues/36)) ([0267046](https://github.com/ent-security/aws-ent-deploy-role/commit/026704611a546cfc0b40d7415e37a1f2373e7d1a))

## [1.0.4](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.3...v1.0.4) (2026-11-13)


### Bug Fixes

* grant deploy role Glue user-defined-function access so decommission can delete the CUR database ([#35](https://github.com/ent-security/aws-ent-deploy-role/issues/35)) ([1a98630](https://github.com/ent-security/aws-ent-deploy-role/commit/1a98630ecda316fe824bf029e57e127913f3b365))

## [1.0.3](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.2...v1.0.3) (2026-10-15)


### Bug Fixes

* grant deploy role ElastiCache user and user-group access for Redis IAM auth ([#33](https://github.com/ent-security/aws-ent-deploy-role/issues/33)) ([c3dfe92](https://github.com/ent-security/aws-ent-deploy-role/commit/c3dfe92b6f2f9bf463ae15e0b0581aa6f98ba7d3))

## [1.0.2](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.1...v1.0.2) (2026-09-09)


### Bug Fixes

* grant deploy role bootstrap-role cleanup IAM actions (ENT-1415) ([#28](https://github.com/ent-security/aws-ent-deploy-role/issues/28)) ([fe996d4](https://github.com/ent-security/aws-ent-deploy-role/commit/fe996d43dcda2e5232ba24c3c0907bc1c87e9d8c))

## [1.0.1](https://github.com/ent-security/aws-ent-deploy-role/compare/v1.0.0...v1.0.1) (2026-08-24)


### Bug Fixes

* deploy role servicequotas default-quota + list reads for GPU capability checks (PLA-3001) ([#23](https://github.com/ent-security/aws-ent-deploy-role/issues/23)) ([f476591](https://github.com/ent-security/aws-ent-deploy-role/commit/f476591905d91c66e1abd6821de512472099836b))
* grant deploy role s3:GetAccountPublicAccessBlock for account-level BPA verification ([#25](https://github.com/ent-security/aws-ent-deploy-role/issues/25)) ([295835b](https://github.com/ent-security/aws-ent-deploy-role/commit/295835b35a9ac4e887a11946e04fe9da87197327))
