from datetime import datetime

from pydantic import BaseModel, Field

from app.domains.payments.models.payment import PaymentStatus


class CreatePaymentRequest(BaseModel):
    booking_id: int


class CreatePaymentResponse(BaseModel):
    payment_id: int
    ziina_intent_id: str
    redirect_url: str
    amount: int = Field(description="Amount in minor units (e.g. 15000 = 150.00)")
    currency: str


class PaymentStatusResponse(BaseModel):
    payment_id: int
    booking_id: int | None = None
    tournament_id: int | None = None
    ziina_intent_id: str
    status: PaymentStatus
    amount: int
    currency: str
    paid_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RefundRequest(BaseModel):
    payment_id: int
    amount: int | None = Field(
        None, description="Partial refund amount in fils; null = full refund"
    )


class RefundResponse(BaseModel):
    payment_id: int
    refund_id: str
    amount: int
    status: str


class WebhookPayload(BaseModel):
    event: str
    data: dict
