from datetime import datetime

from pydantic import BaseModel, Field

from app.domains.payments.models.wallet import TransactionType


class WalletResponse(BaseModel):
    user_id: int
    balance: int = Field(description="Balance in minor units (e.g. 15000 = 150.00)")
    balance_display: str = Field(description="Human-readable balance, e.g. '150.00 ₽'")
    currency: str

    model_config = {"from_attributes": True}


class WalletTransactionResponse(BaseModel):
    id: int
    amount: int
    type: TransactionType
    reference_type: str | None = None
    reference_id: int | None = None
    description: str | None = None
    balance_after: int
    created_at: datetime

    model_config = {"from_attributes": True}


class WalletTransactionsListResponse(BaseModel):
    transactions: list[WalletTransactionResponse]
    balance: int
    currency: str
