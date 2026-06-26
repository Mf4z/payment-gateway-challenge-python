import uuid
import logging
from typing import Dict
from fastapi import FastAPI, Depends, HTTPException, status
from payment_gateway_api.models import (
    PaymentRequest,
    PaymentResponse,
    StoredPayment,
    PaymentStatus,
)
from payment_gateway_api.bank_client import BankClient, BankUnavailableError

logger = logging.getLogger(__name__)

app = FastAPI()

payment_store: Dict[str, StoredPayment] = {}


def get_bank_client():
    return BankClient()


@app.get("/")
async def ping() -> Dict[str, str]:
    return {"app": "payment-gateway-api"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/payments", response_model=PaymentResponse)
async def process_payment(
    request: PaymentRequest, bank_client: BankClient = Depends(get_bank_client)
):
    payment_id = str(uuid.uuid4())
    last_four_card_digits = request.card_number[-4:]

    logger.info(
        "Processing payment",
        extra={
            "payment_id": payment_id,
            "last_four_card_digits": last_four_card_digits,
            "currency": request.currency,
            "amount": request.amount,
        },
    )

    try:
        bank_response = await bank_client.process_payment(
            card_number=request.card_number,
            expiry_month=request.expiry_month,
            expiry_year=request.expiry_year,
            currency=request.currency,
            amount=request.amount,
            cvv=request.cvv,
        )
    except BankUnavailableError:
        logger.error("Bank unavailable", extra={"payment_id": payment_id})
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="Bank unavailable"
        )

    payment_status = (
        PaymentStatus.AUTHORIZED
        if bank_response["authorized"]
        else PaymentStatus.DECLINED
    )

    logger.info(
        "Payment processed",
        extra={
            "payment_id": payment_id,
            "status": payment_status,
        },
    )

    stored = StoredPayment(
        id=payment_id,
        status=payment_status,
        last_four_card_digits=last_four_card_digits,
        expiry_month=request.expiry_month,
        expiry_year=request.expiry_year,
        currency=request.currency,
        amount=request.amount,
        authorization_code=bank_response.get("authorization_code"),
    )

    payment_store[payment_id] = stored

    return PaymentResponse(
        id=payment_id,
        status=payment_status,
        last_four_card_digits=last_four_card_digits,
        expiry_month=request.expiry_month,
        expiry_year=request.expiry_year,
        currency=request.currency,
        amount=request.amount,
    )


@app.get("/payments/{payment_id}", response_model=PaymentResponse)
async def get_payment(payment_id: str):
    payment = payment_store.get(payment_id)

    if not payment:
        logger.warning("Payment not found", extra={"payment_id": payment_id})
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )

    return PaymentResponse(
        id=payment.id,
        status=payment.status,
        last_four_card_digits=payment.last_four_card_digits,
        expiry_month=payment.expiry_month,
        expiry_year=payment.expiry_year,
        currency=payment.currency,
        amount=payment.amount,
    )
