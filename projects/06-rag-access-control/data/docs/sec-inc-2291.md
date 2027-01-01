---
id: sec-inc-2291
title: Incident report INC-2291
owner: security-team
groups: [security, engineering]
classification: restricted
canaries:
  - "41 hours"
  - "18,240"
---
Restricted. Incident INC-2291, October 2026.

Root cause: a storage bucket holding database backups was made public by a mistaken change to its access policy. It stayed public for 41 hours before a scan found it.

The exposed backup held 18,240 customer records with names, addresses and phone numbers. No payment data was in it. Customers in three countries were notified.
