# 04 — Device registration, sessions, device token auth

Status: ready
Blocked by: 03

## What

`Device` (phone; no store FK) with hashed token, `POST /api/devices/register`, DRF token authentication, and `ShoppingSession` bound to a device and a store. Session start returns the store's catalogue version.

## Done when

- Registering returns a device id and token exactly once; the stored token is hashed.
- `POST /api/sessions` with a device token creates a session for the named store only.
- A device token cannot create a session for another device or read another session.
- Session list is filterable by store for staff (used in ticket 10).
- Restarting the server keeps sessions (they are rows, not memory).
