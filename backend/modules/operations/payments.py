"""Payment gateway interface (FR-14.3). No gateway is connected yet: online payments need a
merchant account (for example Razorpay or a bank's UPI collect API) and a decision by the
mahal. A gateway implementation must make create_order idempotent on the key it is given and
verify webhook signatures before anything is posted to the books."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from django.conf import settings
from django.utils.module_loading import import_string


@dataclass(frozen=True)
class PaymentOrder:
    reference: str
    amount: Decimal
    checkout_url: str


class PaymentGateway(Protocol):
    def create_order(
        self, *, amount: Decimal, purpose: str, idempotency_key: str
    ) -> PaymentOrder: ...

    def verify_webhook(self, body: bytes, signature: str) -> dict: ...


class NotConfigured(RuntimeError):
    pass


class NoGateway:
    def create_order(self, *, amount: Decimal, purpose: str, idempotency_key: str) -> PaymentOrder:
        raise NotConfigured("Online payments are not set up.")

    def verify_webhook(self, body: bytes, signature: str) -> dict:
        raise NotConfigured("Online payments are not set up.")


def gateway() -> PaymentGateway:
    return import_string(settings.PAYMENT_GATEWAY)()
