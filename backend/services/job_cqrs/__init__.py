"""Job Service application layer, organised as CQRS.

Commands change job state through command handlers; queries read job state
through query handlers and return read-focused DTOs. Both sides share the Job
Service's own database: the separation is in responsibilities and code paths,
not in storage. HTTP routing lives in ``services.job``; infrastructure
adapters live in ``adapters``.
"""
