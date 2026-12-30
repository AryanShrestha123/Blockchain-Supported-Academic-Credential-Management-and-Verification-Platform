"""All blockchain access lives here. The rest of the app never touches web3 directly."""
import json
from django.conf import settings
from web3 import Web3

STATUS_NAMES = ['None', 'Valid', 'Revoked', 'Replaced']


class ChainError(Exception):
    pass


def _w3():
    return Web3(Web3.HTTPProvider(settings.CHAIN_RPC_URL, request_kwargs={'timeout': 10}))


def _contract(w3):
    if not settings.CHAIN_CONTRACT_ADDRESS:
        raise ChainError('CHAIN_CONTRACT_ADDRESS is not set')
    with open(settings.CHAIN_ABI_PATH) as f:
        abi = json.load(f)['abi']
    return w3.eth.contract(address=Web3.to_checksum_address(settings.CHAIN_CONTRACT_ADDRESS), abi=abi)


def id_to_bytes32(cert_id) -> bytes:
    """Certificate UUID -> bytes32 on-chain id (keccak256 of the UUID text, same as ethers.id)."""
    return bytes(Web3.keccak(text=str(cert_id)))


def id_to_hex(cert_id) -> str:
    return '0x' + id_to_bytes32(cert_id).hex()


def hash_to_bytes32(file_hash_hex: str) -> bytes:
    return bytes.fromhex(file_hash_hex.removeprefix('0x'))


def _send(w3, contract_fn):
    if not settings.CHAIN_ISSUER_PRIVATE_KEY:
        raise ChainError('CHAIN_ISSUER_PRIVATE_KEY is not set')
    account = w3.eth.account.from_key(settings.CHAIN_ISSUER_PRIVATE_KEY)
    estimate = contract_fn.estimate_gas({'from': account.address})
    tx = contract_fn.build_transaction({
        'from': account.address,
        'nonce': w3.eth.get_transaction_count(account.address),
        'chainId': w3.eth.chain_id,
        'gas': int(estimate * 1.3),          # safety margin: estimates can be slightly low
    })
    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
    if receipt.status != 1:
        raise ChainError('Transaction failed on-chain')
    return tx_hash.hex() if tx_hash.hex().startswith('0x') else '0x' + tx_hash.hex()


def register(cert_id, file_hash_hex) -> str:
    try:
        w3 = _w3()
        c = _contract(w3)
        return _send(w3, c.functions.register(id_to_bytes32(cert_id), hash_to_bytes32(file_hash_hex)))
    except ChainError:
        raise
    except Exception as e:
        raise ChainError(f'register failed: {e}') from e


def replace(old_id, new_id, new_hash_hex) -> str:
    try:
        w3 = _w3()
        c = _contract(w3)
        return _send(w3, c.functions.replace(id_to_bytes32(old_id), id_to_bytes32(new_id), hash_to_bytes32(new_hash_hex)))
    except ChainError:
        raise
    except Exception as e:
        raise ChainError(f'replace failed: {e}') from e


def revoke(cert_id) -> str:
    try:
        w3 = _w3()
        c = _contract(w3)
        return _send(w3, c.functions.revoke(id_to_bytes32(cert_id)))
    except ChainError:
        raise
    except Exception as e:
        raise ChainError(f'revoke failed: {e}') from e


def get_record(cert_id) -> dict:
    """Free read. Raises ChainError if the chain cannot be reached."""
    try:
        w3 = _w3()
        c = _contract(w3)
        file_hash, issuer, status, issued_at, updated_at, replaced_by, replaces = \
            c.functions.getRecord(id_to_bytes32(cert_id)).call()
    except ChainError:
        raise
    except Exception as e:
        raise ChainError(f'chain unreachable: {e}') from e
    return {
        'status': STATUS_NAMES[status],
        'file_hash': '0x' + bytes(file_hash).hex(),
        'issuer': issuer,
        'issued_at': issued_at,
        'updated_at': updated_at,
        'replaced_by': '0x' + bytes(replaced_by).hex(),
        'replaces': '0x' + bytes(replaces).hex(),
        'contract': settings.CHAIN_CONTRACT_ADDRESS,
    }
