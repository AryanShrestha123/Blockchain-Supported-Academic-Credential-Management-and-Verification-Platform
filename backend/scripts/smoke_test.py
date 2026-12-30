"""End-to-end check of the full certificate lifecycle against a running backend + chain.
Usage:  python scripts/smoke_test.py [username] [password]
Prints PASS/FAIL for every check, including the supervisor's lifecycle:
original issuance -> correction -> replacement -> subsequent revocation, checked via old/new QR and files.
"""
import sys
import requests

BASE = 'http://127.0.0.1:8000/api'
user = sys.argv[1] if len(sys.argv) > 1 else 'staff'
pw = sys.argv[2] if len(sys.argv) > 2 else 'staffpass123'
fails = 0


def check(label, got, expected):
    global fails
    ok = got == expected
    fails += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}  {label:<58} -> {got}" + ('' if ok else f'  (expected {expected})'))


def qr(cid):
    return requests.get(f'{BASE}/verify/{cid}/').json()


def file_check(cid, data):
    return requests.post(f'{BASE}/verify/{cid}/file/', files={'file': ('c.pdf', data, 'application/pdf')}).json()


tok = requests.post(f'{BASE}/auth/login/', json={'username': user, 'password': pw}).json()['token']
H = {'Authorization': f'Token {tok}'}
data = {'student_name': 'Asha Rai', 'student_ref': 'S1000123', 'award_title': 'BSc (Hons) Computer Science',
        'classification': 'Second Class', 'award_date': '2027-06-30'}

r = requests.post(f'{BASE}/certificates/', headers=H, json=data)
check('issue v1 (needs login, returns 201)', r.status_code, 201)
v1 = r.json()['id']
pdf1 = requests.get(f'{BASE}/certificates/{v1}/pdf/', headers=H).content

check('v1 QR lookup', qr(v1)['outcome'], 'Valid')
check('v1 original file', file_check(v1, pdf1)['outcome'], 'Valid')
check('v1 tampered file', file_check(v1, pdf1 + b'\n%tampered')['outcome'], 'Mismatched')
check('unknown id', qr('00000000-0000-4000-8000-000000000000')['outcome'], 'Unknown')
check('issue without login is blocked', requests.post(f'{BASE}/certificates/', json=data).status_code, 401)

# ---- correction -> replacement (the classification was wrong) ----
fixed = {**data, 'classification': 'First Class', 'change_reason': 'Classification corrected'}
r = requests.post(f'{BASE}/certificates/{v1}/replace/', headers=H, json=fixed)
check('replace v1 (returns 201)', r.status_code, 201)
v2 = r.json()['id']
pdf2 = requests.get(f'{BASE}/certificates/{v2}/pdf/', headers=H).content
check('v2 has a different id and a different file', (v1 != v2) and (pdf1 != pdf2), True)

old_qr = qr(v1)
check('old QR  -> Replaced', old_qr['outcome'], 'Replaced')
check('old QR  -> points to the new version', (old_qr.get('replacement') or {}).get('id'), v2)
check('old file against old id -> Replaced (genuine, superseded)', file_check(v1, pdf1)['outcome'], 'Replaced')
new_qr = qr(v2)
check('new QR  -> Valid (its own status)', new_qr['outcome'], 'Valid')
check('new QR  -> says it replaces an earlier version', new_qr.get('replaces_earlier_version'), True)
check('new file against new id -> Valid', file_check(v2, pdf2)['outcome'], 'Valid')
check('old file against NEW id -> Mismatched', file_check(v2, pdf1)['outcome'], 'Mismatched')
check('new file against OLD id -> Mismatched', file_check(v1, pdf2)['outcome'], 'Mismatched')

hist = requests.get(f'{BASE}/certificates/{v2}/history/', headers=H).json()
check('staff history lists 2 versions in order', [h['version'] for h in hist], [1, 2])
check('staff history statuses', [h['status'] for h in hist], ['Replaced', 'Valid'])
check('history needs login', requests.get(f'{BASE}/certificates/{v2}/history/').status_code, 401)
check('cannot replace an already replaced certificate', requests.post(f'{BASE}/certificates/{v1}/replace/', headers=H, json=fixed).status_code, 409)
check('cannot revoke a replaced certificate', requests.post(f'{BASE}/certificates/{v1}/revoke/', headers=H).status_code, 409)

# ---- subsequent revocation of the replacement ----
check('revoke v2 (returns 200)', requests.post(f'{BASE}/certificates/{v2}/revoke/', headers=H).status_code, 200)
check('new QR after revoke -> Revoked', qr(v2)['outcome'], 'Revoked')
check('new file after revoke -> Revoked', file_check(v2, pdf2)['outcome'], 'Revoked')
check('old QR still Replaced (record preserved)', qr(v1)['outcome'], 'Replaced')
hist = requests.get(f'{BASE}/certificates/{v1}/history/', headers=H).json()
check('history after revoke', [h['status'] for h in hist], ['Replaced', 'Revoked'])

print('\nALL CHECKS PASSED' if fails == 0 else f'\n{fails} CHECK(S) FAILED')
sys.exit(1 if fails else 0)
