"""
Script to generate Upstox Access Token.

Usage:
    python scripts/upstox_auth.py

Requirements:
    - UPSTOX_CLIENT_ID, UPSTOX_CLIENT_SECRET, UPSTOX_REDIRECT_URI in .env
"""

import os
import sys
import webbrowser
import requests
from urllib.parse import urlencode

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from dotenv import load_dotenv, set_key
    load_dotenv()
except ImportError:
    print("❌ python-dotenv not installed. Run: pip install python-dotenv")
    sys.exit(1)

def main():
    print("🔐 Upstox Authentication Helper")
    print("="*40)

    client_id = os.getenv("UPSTOX_CLIENT_ID")
    client_secret = os.getenv("UPSTOX_CLIENT_SECRET")
    redirect_uri = os.getenv("UPSTOX_REDIRECT_URI")

    if not all([client_id, client_secret, redirect_uri]):
        print("❌ Missing credentials in .env file.")
        print("Please ensure UPSTOX_CLIENT_ID, UPSTOX_CLIENT_SECRET, and UPSTOX_REDIRECT_URI are set.")
        return

    # 1. Generate Login URL
    base_url = "https://api.upstox.com/v2/login/authorization/dialog"
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
    }
    login_url = f"{base_url}?{urlencode(params)}"

    print(f"\n1. Opening login page in browser...")
    print(f"   URL: {login_url}")
    
    webbrowser.open(login_url)

    # 2. Get Code from User
    print("\n2. Please login, authorize, and copy the 'code' parameter from the redirect URL.")
    auth_code = input("   Enter Auth Code: ").strip()

    if not auth_code:
        print("❌ Authorization code cannot be empty.")
        return

    # 3. Exchange Code for Access Token
    print("\n3. Exchanging code for access token...")
    
    token_url = "https://api.upstox.com/v2/login/authorization/token"
    headers = {
        'accept': 'application/json',
        'Content-Type': 'application/x-www-form-urlencoded',
    }
    data = {
        'code': auth_code,
        'client_id': client_id,
        'client_secret': client_secret,
        'redirect_uri': redirect_uri,
        'grant_type': 'authorization_code',
    }

    try:
        response = requests.post(token_url, headers=headers, data=data)
        
        if response.status_code == 200:
            token_data = response.json()
            access_token = token_data.get('access_token')
            
            if access_token:
                print("\n✅ Access Token Generated Successfully!")
                
                # Save to .env
                env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
                set_key(env_path, "UPSTOX_ACCESS_TOKEN", access_token)
                
                print(f"   Saved to {env_path}")
                print(f"   Expiry: 24 hours (approx)")
            else:
                print("❌ Access token not found in response.")
                print(token_data)
        else:
            print(f"❌ Failed to generate token. Status: {response.status_code}")
            print(response.text)

    except Exception as e:
        print(f"❌ Error during token exchange: {e}")

if __name__ == "__main__":
    main()
