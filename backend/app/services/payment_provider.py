from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
import secrets
from typing import Dict, Any

from app.core.config import settings


class PaymentResult:
    def __init__(self, status: str, provider: str, reference: str, notes: str = ""):
        self.status = status
        self.provider = provider
        self.reference = reference
        self.notes = notes


class PaymentProvider(ABC):
    """
    Payment provider abstraction.
    Never stores payment card details or fabricates live payment gateway confirmations.
    """

    @abstractmethod
    def create_checkout_intent(self, invoice_number: str, amount: Decimal, currency: str) -> Dict[str, Any]:
        ...

    @abstractmethod
    def record_settlement(
        self,
        invoice_number: str,
        amount: Decimal,
        reference: str = "",
        notes: str = "",
    ) -> PaymentResult:
        ...


class ManualInvoiceProvider(PaymentProvider):
    def create_checkout_intent(self, invoice_number: str, amount: Decimal, currency: str) -> Dict[str, Any]:
        return {
            "provider": "manual",
            "mode": "manual_invoice",
            "invoice_number": invoice_number,
            "amount": str(amount),
            "currency": currency,
            "instructions": "Submit bank transfer / wire payment referencing the invoice number. Platform admin records confirmed settlement.",
        }

    def record_settlement(
        self,
        invoice_number: str,
        amount: Decimal,
        reference: str = "",
        notes: str = "",
    ) -> PaymentResult:
        ref = reference or f"MANUAL-{invoice_number}-{secrets.token_hex(4).upper()}"
        return PaymentResult(
            status="recorded",
            provider="manual",
            reference=ref,
            notes=notes or "Manually recorded payment settlement",
        )


class SandboxPaymentProvider(PaymentProvider):
    def create_checkout_intent(self, invoice_number: str, amount: Decimal, currency: str) -> Dict[str, Any]:
        intent_id = f"sbx_intent_{secrets.token_hex(8)}"
        return {
            "provider": "sandbox",
            "mode": "sandbox_test",
            "intent_id": intent_id,
            "invoice_number": invoice_number,
            "amount": str(amount),
            "currency": currency,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "instructions": "Sandbox test mode. No real card is charged and no card details are stored.",
        }

    def record_settlement(
        self,
        invoice_number: str,
        amount: Decimal,
        reference: str = "",
        notes: str = "",
    ) -> PaymentResult:
        ref = reference or f"SBX-{secrets.token_hex(6).upper()}"
        return PaymentResult(
            status="sandbox_settled",
            provider="sandbox",
            reference=ref,
            notes=notes or "Sandbox test settlement recorded (non-production)",
        )


def get_payment_provider(provider_name: str | None = None) -> PaymentProvider:
    selected = (provider_name or settings.PAYMENT_PROVIDER or "sandbox").lower()
    if selected == "manual":
        return ManualInvoiceProvider()
    return SandboxPaymentProvider()
