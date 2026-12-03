"""The payment seam (ADR-0003).

CartSense's bill and transaction do not depend on a payment. A real gateway is
one adapter: implement `PaymentProvider.initiate` and return a Payment.
"""

import uuid

from carts.models import Payment


class PaymentProvider:
    name = "abstract"

    def initiate(self, transaction):
        raise NotImplementedError


class FakePaymentProvider(PaymentProvider):
    """A placeholder that succeeds immediately.

    shortcut: no delay, no callback and no failure path. A real adapter creates
    the payment PENDING, redirects or hands off, and updates it from a webhook.
    """

    name = "fake"

    def initiate(self, transaction):
        return Payment.objects.create(
            transaction=transaction,
            provider=self.name,
            amount_paise=transaction.total_paise,
            status=Payment.Status.SUCCEEDED,
            provider_ref="FAKE-" + uuid.uuid4().hex[:12].upper(),
        )


def get_provider():
    return FakePaymentProvider()


def payment_payload(payment):
    if payment is None:
        return None
    return {
        "provider": payment.provider,
        "amount_paise": payment.amount_paise,
        "status": payment.status,
        "provider_ref": payment.provider_ref,
        "created_at": payment.created_at.isoformat(),
        "placeholder": payment.provider == FakePaymentProvider.name,
    }
