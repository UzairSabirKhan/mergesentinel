"""Dashboard authentication: a Clerk session token in the Authorization header only (D-217).

Verified offline with the instance's PEM public key (RS256): signature, exp and nbf, and azp
against the dashboard origins (Clerk's guidance for networkless verification). Anything else is
refused with 401, which the dashboard turns into a redirect to sign-in (FR15.9, as assumed).
The tenant is the token's active organization, or the user when none is active.
"""

import logging
from dataclasses import dataclass

import jwt
from fastapi import HTTPException, Request

LEEWAY_SECONDS = 5
log = logging.getLogger("ms_hosted.auth")


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str


def _refuse(reason: str) -> HTTPException:
    return HTTPException(401, reason, headers={"WWW-Authenticate": "Bearer"})


def verify(token: str, public_key: str, parties: tuple[str, ...]) -> Principal:
    if not public_key:
        raise _refuse("session verification is not configured")
    try:
        claims = jwt.decode(token, public_key, algorithms=["RS256"], leeway=LEEWAY_SECONDS,
                            options={"require": ["exp", "nbf", "sub"]})  # fmt: skip
    except jwt.PyJWTError as exc:
        # Which check failed (expired, not yet valid, signature) goes to the log, never the token.
        log.warning("session refused: %s", type(exc).__name__)
        raise _refuse("invalid session") from exc
    if claims.get("azp") not in parties:
        raise _refuse("session issued for another origin")
    org = claims.get("o") if isinstance(claims.get("o"), dict) else {}
    tenant = org.get("id") or claims.get("org_id") or claims["sub"]
    return Principal(claims["sub"], tenant)


def principal(request: Request) -> Principal:
    header = request.headers.get("Authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value:
        raise _refuse("missing session")
    settings = request.app.state.settings
    return verify(value.strip(), settings.clerk_jwt_key, settings.clerk_authorized_parties)
