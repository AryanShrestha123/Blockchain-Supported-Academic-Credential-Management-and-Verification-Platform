"""Issue (or correct) a demo certificate and save its PDF, for live demos.
  python scripts/issue_demo.py                 -> issues a new certificate, saves demo_<id>.pdf
  python scripts/issue_demo.py replace <id>    -> issues a corrected version that replaces <id>
  python scripts/issue_demo.py revoke <id>     -> revokes <id>
Login: set DEMO_USER / DEMO_PASS environment variables if yours differ from staff / staffpass123.
"""
import os
import sys
import requests

BASE = 'http://127.0.0.1:8000/api'
tok = requests.post(f'{BASE}/auth/login/', json={
    'username': os.getenv('DEMO_USER', 'staff'), 'password': os.getenv('DEMO_PASS', 'staffpass123')}).json()['token']
H = {'Authorization': f'Token {tok}'}
data = {'student_name': 'Asha Rai', 'student_ref': 'S1000123', 'award_title': 'BSc (Hons) Computer Science',
        'classification': 'Second Class', 'award_date': '2027-06-30'}


def save(cid):
    pdf = requests.get(f'{BASE}/certificates/{cid}/pdf/', headers=H).content
    name = f'demo_{cid[:8]}.pdf'
    open(name, 'wb').write(pdf)
    print('PDF saved as', name)


if len(sys.argv) > 2 and sys.argv[1] == 'replace':
    r = requests.post(f'{BASE}/certificates/{sys.argv[2]}/replace/', headers=H,
                      json={**data, 'classification': 'First Class', 'change_reason': 'Classification corrected'})
    print(r.status_code, r.json()); save(r.json()['id']) if r.ok else None
elif len(sys.argv) > 2 and sys.argv[1] == 'revoke':
    r = requests.post(f'{BASE}/certificates/{sys.argv[2]}/revoke/', headers=H)
    print(r.status_code, r.json())
else:
    r = requests.post(f'{BASE}/certificates/', headers=H, json=data)
    print(r.status_code, r.json()); save(r.json()['id']) if r.ok else None
