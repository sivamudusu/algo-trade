import requests
import json
from datetime import date, timedelta

url = "http://localhost:8001/api/backtests/"
payload = {
    "name": "",
    "symbol": "RELIANCE.NS",
    "start_date": "2025-12-02",
    "end_date": "2025-12-31",
    "initial_capital": 100000,
    "strategy_type": "VWAPMeanReversionStrategy",
    "strategy_config": {
        "strategy_type": "VWAPMeanReversionStrategy",
        "parameters": {}
    }
}

print(f"Sending request to {url}...")
print(f"Payload: {json.dumps(payload, indent=2)}")

response = requests.post(url, json=payload)

print(f"Status Code: {response.status_code}")
try:
    print(f"Response: {json.dumps(response.json(), indent=2)}")
except:
    print(f"Raw Response: {response.text}")
