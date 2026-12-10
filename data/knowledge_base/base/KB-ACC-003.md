---
id: KB-ACC-003
title: Single sign-on (SSO)
topic: account.sso
effective_date: 2026-03-01
status: current
---
Single sign-on (SSO) is available on the Business and Enterprise plans. Lumen supports SAML 2.0 identity providers such as Okta and Microsoft Entra ID. Workspace Owners and Admins can configure SSO under Settings > Security > Single sign-on by uploading the identity provider metadata and verifying a domain. Once SSO is working, an Owner can choose to enforce SSO so that all members must sign in through the identity provider. Automatic user provisioning with SCIM is available on the Enterprise plan only. Guests are not covered by SSO enforcement and continue to sign in with email. Changing the identity provider requires updating the metadata and re-verifying the domain, which may sign members out.
