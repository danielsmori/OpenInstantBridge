# Project rename: OpenInstantBridge

OpenInstantBridge is the current name of the project formerly called OpenFedNow. The GitHub repository is now [danielsmori/OpenInstantBridge](https://github.com/danielsmori/OpenInstantBridge); the former repository URL redirects. The software remains an independent synthetic reference project, with no Federal Reserve, payment-network, or core-provider affiliation.

## Current names

| Item | Current value |
| --- | --- |
| Repository and clone URL | `https://github.com/danielsmori/OpenInstantBridge.git` |
| Maven coordinates for the next build | `io.openinstantbridge:openinstantbridge` |
| JAR and release asset prefix for future releases | `openinstantbridge` |
| Container image path for future releases | `ghcr.io/danielsmori/openinstantbridge` (lowercase, as required by the registry) |
| Helm chart name | `openinstantbridge` |
| Optional Compose image setting | `OPENINSTANTBRIDGE_IMAGE` |

The first tagged release, `0.1.0`, predates this rename. Its published image remains `ghcr.io/danielsmori/open-fednow:0.1.0`, and its release assets retain their original names. The Helm values file keeps that published image as its default until a new image is available. Do not infer that the new image path already has a published tag. The release workflow will publish to the new path on a future tag; verify package visibility and update the Helm image and tag after publication.

The Helm chart and default Secret names now use the new project name. Existing installations should review resource names and supply their existing Secret names through values before upgrading; a chart rename is not an in-place identity change for Kubernetes resources.

## Compatibility identifiers

The Java source package `io.openfednow`, `OpenFedNowApplication` launcher, harness `OpenFedNowDriver`, Spring property prefix `openfednow.*`, default local database names, and existing `/fednow/*` routes remain stable. They are code/configuration interfaces or references to the FedNow rail, not the current project title. Renaming them as a text substitution would break existing deployment settings and integrations. The former `OPENFEDNOW_IMAGE`, `OPENFEDNOW_VERSION`, and `OPENFEDNOW_REVISION` Compose variables remain accepted as fallbacks while the new names take precedence.

Historical evidence bundles and their checksums remain unchanged. A report recorded before the rename may mention OpenFedNow, the earlier GitHub URL, former package names, or source paths. Those names describe the evaluated version and should not be rewritten as if the evaluation happened under the new identity.
