import httpx

BANK_SIMULATOR_URL = "http://localhost:8080/payments"


class BankClient:
    async def process_payment(
        self,
        card_number: str,
        expiry_month: int,
        expiry_year: int,
        currency: str,
        amount: int,
        cvv: str,
    ) -> dict:
        payload = {
            "card_number": card_number,
            "expiry_date": f"{expiry_month:02d}/{expiry_year}",
            "currency": currency,
            "amount": amount,
            "cvv": cvv,
        }
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(BANK_SIMULATOR_URL, json=payload)

        except httpx.ConnectError:
            raise BankUnavailableError()

        if response.status_code == 503:
            raise BankUnavailableError()

        return response.json()


class BankUnavailableError(Exception):
    pass
