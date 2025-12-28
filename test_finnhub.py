# test_finnhub.py
import httpx
from app.core.config import get_settings

def main():
    settings = get_settings()
    api_key = settings.finnhub_api_key

    print("FINNHUB_API_KEY chargé depuis Settings:", api_key)

    symbols = ["AAPL", "MSFT", "SPY", "VWCE", "VWCE.DE"]

    for symbol in symbols:
        r = httpx.get(
            "https://finnhub.io/api/v1/quote",
            params={"symbol": symbol, "token": api_key},
            timeout=10.0,
        )
        print(symbol, r.status_code, r.text)

if __name__ == "__main__":
    main()