from pydantic import BaseModel, field_validator
from datetime import date
from enum import Enum
import re

SUPPORTED_CURRENCIES = {"GBP", "EUR", "USD"}


class PaymentStatus(str, Enum):
    AUTHORIZED = "Authorized"
    DECLINED = "Declined"
    REJECTED = "Rejected"


class PaymentRequest(BaseModel):
    card_number: str
    expiry_date: str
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

    @field_validator("expiry_date")
    @classmethod
    def validate_expiry_date(cls, v):
        if not re.match(r"^\d{2}/\d{4}$", v):
            raise ValueError("Expiry date must be in MM/YYYY format")

        month, year = v.split("/")
        month_int = int(month)
        year_int = int(year)

        if not (1 <= month_int <= 12):
            raise ValueError("Expiry month must be between 01 and 12")

        today = date.today()
        expiry = date(year_int, month_int, 1)

        if expiry < date(today.year, today.month, 1):
            raise ValueError("Card expiry date must be in the future")
        return v

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v):
        if v.upper() not in SUPPORTED_CURRENCIES:
            raise ValueError(f"Currency must be one of {SUPPORTED_CURRENCIES}")
        return v.upper()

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
    expiry_month: str
    expiry_year: str
    currency: str
    amount: int


class StoredPayment(BaseModel):
    id: str
    status: PaymentStatus
    last_four_card_digits: str
    expiry_month: str
    expiry_year: str
    currency: str
    amount: int
    authorization_code: str | None = None
