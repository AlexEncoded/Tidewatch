# ADR-0001: Azure as the platform and GitOps for deployments

[English](0001-azure-and-gitops.md) | [Español](0001-azure-and-gitops.es.md)

- Status: accepted
- Date: 2026-08-15

## Context

Tidewatch needs to demonstrate a complete cloud-native platform without
accidentally provisioning costly resources. Infrastructure, security, and
deployments must remain reproducible.

## Decision

- Azure is the reference cloud provider.
- Terraform defines the network, AKS, ACR, PostgreSQL Flexible Server, and Key
  Vault.
- GitHub Actions validates code, infrastructure, images, and security.
- Helm packages the application, and Argo CD reconciles deployments in AKS.
- Environments with ongoing costs require explicit approval.

## Consequences

This decision supports practice with IaC, CI/CD, GitOps, observability, and
security, with a path toward GPU workloads and distributed processing in
Azure. It also requires careful control of permissions, secrets, and costs
before applying Terraform.

## Alternatives rejected for now

- Local Kubernetes as the primary platform: useful for testing, but it does
  not meet the project's Azure goal.
- Manual deployments from a developer's machine: they are neither auditable
  nor reproducible.
