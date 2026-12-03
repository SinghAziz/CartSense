# The Device is the shopper's phone

The PRD's Device entity carries a `store_id` and a firmware version, which reads like store-owned cart hardware, but §17 of the same PRD answers "Hardware: Mobile Phones", "UI: Phone Interface", and the patent describes the shopper's own phone docked to a passive mount. We therefore treat a **Device** as the shopper's phone installation, and move store association onto the **Shopping Session**; the firmware version becomes the client app version. The physical mount has no identity in the system at all.

## Consequences

- The retailer dashboard's "devices" list means app installations, not a store-owned fleet, and must be worded that way.
- PRD FR-09 device health becomes session heartbeat and client version, not battery or mount telemetry.
- A phone that shops in two stores produces two sessions under two stores, with no store field on the device.

## Considered options

- **Device = store-owned mount**: matches FR-01's wording, but gives identity to hardware that is passive plastic, and contradicts §17.
- **Two entities, mount and phone**: accurate for a production deployment, but doubles the model for a distinction that carries no behaviour in this phase.
