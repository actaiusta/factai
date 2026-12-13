# 1. Use PostgreSQL as the main database

Status: accepted
Date: 2025-03-02

## Context

We need transactions across orders and payments.

## Decision

We use PostgreSQL 16, managed by the cloud provider.

## Consequences

Schema changes go through migrations, run before each deploy.
