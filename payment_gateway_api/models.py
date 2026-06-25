from pydantic import BaseModel, field_validator, model_validator
from datetime import date
from enum import Enum

SUPPORTED_CURRENCIES = {"GBP", "EUR", "USD"}


class PaymentStatus(str, Enum):
    AUTHORIZED = "Authorized"
    DECLINED = "Declined"
    REJECTED = "Rejected"


class PaymentRequest(BaseModel):
    card_number: str
    expiry_month: int
    expiry_year: int
    currency: str
    amount: int
    cvv: str

    @field_validator("card_number")
    @classmethod
    def validate_card_number(cls, v):
        if not v.isdigit():
            raise ValueError("Card number must only contain numeric characters")
        if not (14 <= len(v) <= 19):
            raise ValueError("Card number must be between 14 and 19 digits")
        return v

    @model_validator(mode="after")
    def validate_expiry(self):
        if not (1 <= self.expiry_month <= 12):
            raise ValueError("Expiry month must be between 1 and 12")
        today = date.today()
        expiry = date(self.expiry_year, self.expiry_month, 1)
        if expiry < date(today.year, today.month, 1):
            raise ValueError("Card expiry date must be in the future")
        return self

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v):
        if v.upper() not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Currency must be one of {SUPPORTED_CURRENCIES}")
        return v.upper()

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, v):
        if v <= 0:
            raise ValueError("Amount must be a positive integer")
        return v

    @field_validator("cvv")
    @classmethod
    def validate_cvv(cls, v):
        if not v.isdigit():
            raise ValueError("CVV must only contain numeric characters")
        if not (3 <= len(v) <= 4):
            raise ValueError("CVV must be 3 or 4 characters long")
        return v


class PaymentResponse(BaseModel):
    id: str
    status: PaymentStatus
    last_four_card_digits: str
    expiry_month: int
    expiry_year: int
    currency: str
    amount: int


class StoredPayment(BaseModel):
    id: str
    status: PaymentStatus
    last_four_card_digits: str
    expiry_month: int
    expiry_year: int
    currency: str
    amount: int
    authorization_code: str | None = None
