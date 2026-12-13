# 3. Run background jobs from PostgreSQL

Status: accepted
Date: 2026-10-05

## Context

RabbitMQ needed an operator of its own, for less than a hundred jobs an hour.

## Decision

Jobs are rows of a table in PostgreSQL, taken with `SELECT ... FOR UPDATE SKIP LOCKED`.
This supersedes decision 2.

## Consequences

One service less to run; jobs share the database with the API.
