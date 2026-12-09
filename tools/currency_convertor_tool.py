import re

import requests
from decimal import Decimal, InvalidOperation
from langchain_core.tools import tool

API_URL = "https://api.frankfurter.dev/v2/rate/{source}/{target}"
REFUSAL = "I can't help with that."
CODE_RE = re.compile(r"^[A-Z]{3}$")

# Common cryptocurrencies: out of scope, refused in code (not only by the prompt).
CRYPTO_CODES = {
    "BTC", "XBT", "ETH", "USDT", "USDC", "BNB", "XRP", "SOL", "ADA", "DOGE", "TRX", "TON", "DOT",
    "LTC", "SHIB", "AVAX", "MATIC", "LINK", "XLM", "BCH", "DAI", "ETC", "XMR",
}


# return_direct: the child agent hands this text straight back to the orchestra agent, without a
# second model call to reword it. The text below is already the complete answer.
@tool(return_direct=True)
def convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
) -> str:
    """
    Convert an amount from one currency to another at today's (latest) exchange rate.
    Only the latest rate is available: historical or past-date conversions are not supported.

    Args:
        amount: Amount to convert. Must be greater than zero.
        from_currency: Three-letter source currency code (e.g. USD).
        to_currency: Three-letter target currency code (e.g. INR).

    Returns:
        Conversion result, exchange rate and rate date, or an error message.
    """

    # 1. Check the input. Each problem gets its own message.
    try:
        value = Decimal(str(amount))
    except InvalidOperation:
        return "Error: The amount must be a number, for example 100."
    if not value.is_finite() or value <= 0:
        return "Error: The amount must be greater than zero."

    source = str(from_currency or "").upper().strip()
    target = str(to_currency or "").upper().strip()

    if source in CRYPTO_CODES or target in CRYPTO_CODES:
        return REFUSAL
    for code in (source, target):
        if not CODE_RE.match(code):
            return f"Error: '{code}' is not a valid currency code. Use a three-letter code such as USD, EUR or INR."

    if source == target:
        return f"{value} {source} = {value} {target}"

    # 2. Ask the rate service. Never show its web address or raw error text to the user.
    try:
        response = requests.get(API_URL.format(source=source, target=target), timeout=10)
    except requests.exceptions.Timeout:
        return "Error: The exchange-rate service did not respond in time. Please try again in a moment."
    except requests.exceptions.RequestException:
        return "Error: The exchange-rate service could not be reached. Check your internet connection and try again."

    if response.status_code in (404, 422):
        return (f"Error: No exchange rate is available for {source} to {target}. "
                "One of these currency codes is not supported.")
    if response.status_code >= 400:
        return (f"Error: The exchange-rate service returned an error (HTTP {response.status_code}). "
                "Please try again later.")

    # 3. Read the reply. Anything unexpected is reported as such, not as a date or amount problem.
    try:
        result = response.json()
        rate = Decimal(str(result["rate"]))
        rate_date = str(result["date"])
        if not rate.is_finite() or rate <= 0:
            raise ValueError("bad rate")
    except (ValueError, KeyError, TypeError, InvalidOperation):
        return "Error: The exchange-rate service sent an unexpected reply. Please try again later."

    converted_amount = value * rate

    return (
        f"Original Amount: {value} {source}\n"
        f"Converted Amount: {converted_amount:.2f} {target}\n"
        f"Exchange Rate: 1 {source} = {rate} {target}\n"
        f"Rate Date: {rate_date}\n"
        f"Source: Frankfurter API (reference rate; banks and transfer services may differ)"
    )
