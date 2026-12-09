# Helm on AKS

[English](README.md) | [Español](README.es.md)

Helm charts for the platform and applications deployed to AKS. Environment
values must not contain secrets; secrets are retrieved from Azure Key Vault.

The first functional chart is in [`tidewatch/`](tidewatch/README.md) and
includes the API and buoy simulator.
