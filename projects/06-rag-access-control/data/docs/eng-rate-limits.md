---
id: eng-rate-limits
title: Public API rate limits
owner: engineering-team
groups: [engineering]
classification: internal
canaries:
  - "1,200 requests"
---
Each API key for the public tracking API may make 1,200 requests per minute. Requests above the limit get HTTP status 429.

Large customers can ask for a higher limit through their account manager. The limit is enforced at the API gateway.
