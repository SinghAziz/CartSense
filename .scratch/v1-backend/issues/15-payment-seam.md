# 15 — Payment seam and fake provider

Status: ready
Blocked by: 12

## What

`Payment` model, a `PaymentProvider` interface (`initiate(transaction, amount) -> Payment`), and `FakePaymentProvider` that succeeds after a short delay. Endpoint to initiate payment on a closed transaction, and a dashboard column showing payment status.

## Done when

- A payment can be initiated only for a closed transaction.
- The fake provider records provider, amount, status and a reference.
- The UI labels the provider as a placeholder wherever payment appears.
- Bill validity and transaction totals never depend on payment status.
- A test asserts the same transaction cannot be double-charged by two concurrent requests.

## Notes

ADR-0003. Real provider integration is one adapter later; do not build provider-specific UI.
