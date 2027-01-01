---
id: eng-db-failover
title: "Runbook: orders database failover"
owner: engineering-team
groups: [engineering]
classification: internal
canaries:
  - "pg-orders-replica-2"
---
Use this runbook when the primary orders database, pg-orders-1, stops answering.

Step 1: confirm the replica pg-orders-replica-2 is less than 30 seconds behind. Step 2: promote it with the command patronictl failover orders --candidate pg-orders-replica-2. Step 3: check that the orders service reconnects within two minutes.

Open an incident ticket before you start and post updates every 15 minutes.
