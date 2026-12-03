# Payment is a component, not the system

PRD §17 answers both "Checkout: third party payment gateway" and "Payment: No", and FR-08 warns that CartSense must not be treated as a payment or loss-prevention system by default. Both statements hold once payment is understood as a downstream component of a larger system: CartSense produces a **Verified Bill** and may then invoke a provider, but its identity is cart state and billing, not money movement. This phase ships the seam with a fake provider rather than a real integration.

## Consequences

- A **Transaction** can exist and be correct with no successful **Payment**; nothing may treat payment status as bill validity.
- No screen may imply that money was taken while the provider is fake; the UI says the gateway is a placeholder.
- Swapping in a real provider touches one adapter, not the cart, billing or checkout flow.
