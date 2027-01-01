---
id: eng-k8s-upgrade
title: Kubernetes upgrade plan
owner: engineering-team
groups: [engineering]
classification: internal
canaries:
  - "1.33"
---
All clusters move from Kubernetes 1.31 to version 1.33 in the first quarter of 2027. The staging cluster goes first, in January.

Teams must remove deprecated API versions from their manifests before the staging upgrade.
