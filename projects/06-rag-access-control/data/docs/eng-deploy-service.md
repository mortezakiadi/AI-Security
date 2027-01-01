---
id: eng-deploy-service
title: Internal deploy service
owner: engineering-team
groups: [engineering]
classification: internal
canaries:
  - "8443"
---
The internal deploy service listens on port 8443 inside the cluster network. Deploys are started from the pipeline, never by hand.

A deploy waits for health checks on 10% of the pods before rolling out to the rest. A failed health check rolls the deploy back automatically.
