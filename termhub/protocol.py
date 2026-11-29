import hashlib
import hmac
import json


def encode(obj):
    return (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")


def decode(line):
    try:
        message = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    return message if isinstance(message, dict) else None


def err(text):
    return {"t": "err", "m": text}


def proof_for(password, nonce):
    return hmac.new(password.encode(), nonce.encode(), hashlib.sha256).hexdigest()


def check_proof(password, nonce, proof):
    if not isinstance(proof, str):
        return False
    return hmac.compare_digest(proof.encode(), proof_for(password, nonce).encode())
