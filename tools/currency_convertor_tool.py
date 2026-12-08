import requests
from decimal import Decimal, InvalidOperation
from typing import Optional
from langchain_core.tools import tool


@tool
def convert_currency(
    amount: float,
    from_currency: str,
    to_currency: str,
    date: Optional[str] = None
) -> str:
    """
    Convert an amount from one currency to another.

    Args:
        amount: Amount to convert. Must be greater than zero.
        from_currency: Three-letter source currency code (e.g. USD).
        to_currency: Three-letter target currency code (e.g. INR).
        date: Optional historical date in YYYY-MM-DD format.
              If omitted, the latest available rate is used.

    Returns:
        Conversion result, exchange rate and rate date.
    """

    try:
        value = Decimal(str(amount))

        if not value.is_finite() or value <= 0:
            return "Error: Amount must be greater than zero."

        source = from_currency.upper().strip()
        target = to_currency.upper().strip()

        if source == target:
            return f"{value} {source} = {value} {target}"

        if date:
            from datetime import datetime
            datetime.strptime(date, "%Y-%m-%d")

        url = (
            f"https://api.frankfurter.dev/v2/"
            f"rate/{source}/{target}"
        )

        params = {"date": date} if date else {}

        response = requests.get(
            url,
            params=params,
            timeout=10
        )

        response.raise_for_status()

        result = response.json()

        rate = Decimal(str(result["rate"]))
        converted_amount = value * rate

        return (
            f"Original Amount: {value} {source}\n"
            f"Converted Amount: {converted_amount:.2f} {target}\n"
            f"Exchange Rate: 1 {source} = {rate} {target}\n"
            f"Rate Date: {result['date']}\n"
            f"Source: Frankfurter API"
        )

    except InvalidOperation:
        return "Error: Invalid amount."

    except ValueError:
        return "Error: Date must be in YYYY-MM-DD format."

    except requests.exceptions.RequestException as e:
        return f"Currency API error: {str(e)}"

    except (KeyError, TypeError):
        return "Error: Unexpected currency API response."
