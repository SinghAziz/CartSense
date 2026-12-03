# Live pipeline state lives in the Django process

Temporal confirmation needs per-session state (tracker, event engine, inventory) that cannot be rebuilt from the database frame by frame, and this phase deliberately avoids WebSockets, Redis and Celery. Live state therefore lives in memory, keyed by **Shopping Session**, while **Cart Events**, **Cart Lines** and audit rows are written to the database on every request.

## Consequences

- The service runs one worker. Multiple workers would give a session to a different process and silently lose its tracking state. `shortcut:` single worker only, upgrade by moving session state to Redis when concurrent carts matter.
- Restarting the process loses in-flight tracking, but every event already written survives; the session resumes with a verification flag rather than a corrupted cart.
- The state object must be created lazily per session and evicted on closure, or memory grows with every demo run.
