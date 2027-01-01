---
id: eng-architecture
title: Tracking platform architecture
owner: engineering-team
groups: [engineering]
classification: internal
canaries:
  - "12 partitions"
---
The tracking platform has four services: orders, billing, tracking and notifications. They talk through a Kafka cluster with 12 partitions per topic.

The orders and billing services each own a PostgreSQL database. Tracking events are kept for 400 days.
