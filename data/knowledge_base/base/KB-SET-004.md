---
id: KB-SET-004
title: API keys and rate limits
topic: settings.api
effective_date: 2026-03-01
status: current
---
You can create personal API keys under Settings > Developer. A key is shown only once when it is created, so copy it immediately; if you lose it you must create a new key. Lumen recommends rotating keys every 90 days. The API allows 600 requests per minute on the Team plan and 3,000 requests per minute on the Business plan. The Free plan allows 60 requests per minute. Requests above the limit receive an HTTP 429 response with a Retry-After header. Enterprise customers can request custom limits from their success manager. API keys inherit the permissions of the member who created them, so a Guest's key can only reach projects shared with that Guest.
