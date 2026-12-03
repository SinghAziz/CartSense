# Cart Lines snapshot the price they were billed at

PRD §10 requires that a completed transaction can be reconstructed, and forbids price updates from silently rewriting the historical basis of finished bills. We therefore store the unit price on each **Cart Line** at the moment the line is created or incremented, and keep a **Price Record** timeline per **Product** for the store's own audit. The bill reads the snapshot, never the current catalogue price.

## Consequences

- A price change is forward-only: open carts keep the price they already have until a line is added again, and closed bills never move.
- The bill can never disagree with a transaction record because of a later catalogue edit.
- A genuine pricing correction needs an explicit corrective event with a reason, which is exactly the audit trail FR-07 asks for.
