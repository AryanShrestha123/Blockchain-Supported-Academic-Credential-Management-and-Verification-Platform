"""Verification logic: decides one of the six outcomes."""
import hashlib
from datetime import datetime, timezone
from django.conf import settings
from . import chain
from ..models import Certificate


ZERO = '0x' + '00' * 32


def verify(cert_id, file_bytes=None) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    mode = 'file' if file_bytes is not None else 'qr'
    base = {'mode': mode, 'checked_at': now, 'contract': settings.CHAIN_CONTRACT_ADDRESS}

    try:
        rec = chain.get_record(cert_id)
    except chain.ChainError:
        return {**base, 'outcome': 'Temporarily Unverifiable',
                'message': 'The blockchain could not be reached. This is not a verdict on the certificate.'}

    if rec['status'] == 'None':
        return {**base, 'outcome': 'Unknown', 'message': 'No certificate with this identifier is registered.'}

    if settings.RECOGNISED_ISSUERS and rec['issuer'].lower() not in settings.RECOGNISED_ISSUERS:
        return {**base, 'outcome': 'Unknown', 'issuer': rec['issuer'],
                'message': 'Registered by an address that is not a recognised university issuer.'}

    result = {**base, 'issuer': rec['issuer'], 'issued_at': rec['issued_at'], 'updated_at': rec['updated_at'],
              'replacement': None,
              'replaces_earlier_version': rec['replaces'] != ZERO}

    if rec['status'] == 'Replaced':                      # public notice: point to the current version
        newer = Certificate.objects.filter(chain_id=rec['replaced_by']).first()
        if newer:
            result['replacement'] = {'id': str(newer.id),
                                     'verify_url': f"{settings.FRONTEND_BASE_URL}/verify/{newer.id}"}

    if mode == 'file':
        digest = '0x' + hashlib.sha256(file_bytes).hexdigest()
        if digest != rec['file_hash']:
            return {**result, 'outcome': 'Mismatched',
                    'message': 'The uploaded file does not match the registered file.'}
        result['message'] = 'The file matches the registered file. Status: ' + rec['status'] + '.'
        if rec['status'] == 'Replaced':
            result['message'] = 'This is a genuine earlier version, but it has been replaced by a newer certificate.'
    else:
        result['message'] = ('Status only. A QR lookup does not prove that a particular PDF is the '
                             'registered one. Upload the file to check it.')
        if rec['status'] == 'Replaced':
            result['message'] = 'This certificate has been replaced by a newer version. See the current version.'
    result['outcome'] = rec['status']
    return result
