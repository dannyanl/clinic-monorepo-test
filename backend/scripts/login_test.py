import requests
import json
url = "http://127.0.0.1:8000/api/v1/auth/login"
payload = {"email":"superadmin@clinix.app","password":"Admin1234!"}
print('Posting to', url)
r = requests.post(url, json=payload)
print('Status:', r.status_code)
print('Headers:', r.headers)
try:
    print('JSON:', r.json())
except Exception:
    print('Text:', r.text)
