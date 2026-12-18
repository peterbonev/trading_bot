"""Account-specific demo authorization gate; never reads or grants live credentials."""
from __future__ import annotations

from demo_position_reconciliation import need, pin, uint

SCHEMA = "TBDEMOAUTH01"
ALLOWED_INSTRUMENTS = frozenset({"EURUSD", "XAUUSD", "GBPUSD", "XAGUSD"})
ALLOWED_OPERATIONS = frozenset({
    "ORDER_SUBMIT", "ORDER_CANCEL", "PROTECTION_MODIFY", "REDUCE_ONLY", "FLATTEN"
})
FIELDS = {
    "schema", "environment", "broker", "account_alias", "credentials_real_money_access",
    "instruments", "max_exposure", "max_margin", "max_position_quantity",
    "allowed_operations", "expires_ms", "emergency_stop", "credential_scope",
    "granted_by", "evidence_sha256",
}


def _number(value, name):
    need(type(value) in (int, float) and value > 0 and value < float("inf"), name)
    return float(value)


def validate(auth, now_ms):
    """Return pinned metadata only when a demo authorization is currently valid."""
    need(type(auth) is dict and set(auth) == FIELDS and auth.get("schema") == SCHEMA,
         "authorization schema")
    need(auth["environment"] == "demo", "demo environment required")
    need(type(auth["broker"]) is str and auth["broker"].strip(), "broker")
    need(type(auth["account_alias"]) is str and auth["account_alias"].strip(), "account alias")
    need(auth["credentials_real_money_access"] is False, "real-money credential scope forbidden")
    need(auth["emergency_stop"] is True, "emergency stop policy required")
    need(type(auth["credential_scope"]) is str and auth["credential_scope"].strip(),
         "credential scope")
    need(type(auth["granted_by"]) is str and auth["granted_by"].strip(), "grant authority")
    need(type(auth["evidence_sha256"]) is str and len(auth["evidence_sha256"]) == 64 and
         all(c in "0123456789abcdef" for c in auth["evidence_sha256"]), "authorization evidence hash")
    need(uint(now_ms) and uint(auth["expires_ms"]) and auth["expires_ms"] > now_ms,
         "authorization expiration")
    instruments = auth["instruments"]
    need(type(instruments) is list and instruments and len(set(instruments)) == len(instruments) and
         set(instruments) <= ALLOWED_INSTRUMENTS, "instruments")
    operations = auth["allowed_operations"]
    need(type(operations) is list and operations and len(set(operations)) == len(operations) and
         set(operations) <= ALLOWED_OPERATIONS, "operations")
    for key in ("max_exposure", "max_margin", "max_position_quantity"):
        _number(auth[key], key)
    return dict(auth, pin=pin(auth))


def gate(auth, operation, instrument, projected_exposure, projected_margin,
         position_quantity, now_ms):
    """Return (allowed, reason). This is metadata validation, not broker permission."""
    if auth is None:
        return False, "AUTHORIZATION_REQUIRED"
    try:
        valid = validate(auth, now_ms)
    except ValueError:
        return False, "AUTHORIZATION_INVALID"
    if operation not in valid["allowed_operations"]:
        return False, "OPERATION_NOT_AUTHORIZED"
    if instrument not in valid["instruments"]:
        return False, "INSTRUMENT_NOT_AUTHORIZED"
    values = (projected_exposure, projected_margin, position_quantity)
    if any(type(v) not in (int, float) or v < 0 or v >= float("inf") for v in values):
        return False, "INVALID_RISK_VALUE"
    if projected_exposure > valid["max_exposure"]:
        return False, "EXPOSURE_LIMIT"
    if projected_margin > valid["max_margin"]:
        return False, "MARGIN_LIMIT"
    if position_quantity > valid["max_position_quantity"]:
        return False, "POSITION_LIMIT"
    return True, "DEMO_METADATA_ALLOWED"


def status(auth, now_ms):
    if auth is None:
        return dict(schema="TBDEMOAUTHSTATUS01", status="AUTHORIZATION REQUIRED",
                    demo_authorized=False, order_authorized=False,
                    production_authorized=False)
    try:
        valid = validate(auth, now_ms)
    except ValueError:
        return dict(schema="TBDEMOAUTHSTATUS01", status="AUTHORIZATION_INVALID",
                    demo_authorized=False, order_authorized=False,
                    production_authorized=False)
    return dict(schema="TBDEMOAUTHSTATUS01", status="DEMO_METADATA_VALID",
                demo_authorized=True, authorization_pin=valid["pin"],
                order_authorized=False, production_authorized=False)
