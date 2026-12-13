# 2. Use RabbitMQ for background jobs

Status: superseded by [3](0003-jobs-in-postgres.md)
Date: 2025-06-18

## Context

E-mails and invoices are produced outside the request.

## Decision

We use RabbitMQ with one queue per kind of job.

## Consequences

The team runs and monitors one more service.
