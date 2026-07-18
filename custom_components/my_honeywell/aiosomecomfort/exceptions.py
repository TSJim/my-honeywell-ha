"""Exception classes for aiosomecomfort."""

class SomeComfortError(Exception):
    """SomeComfort general error class."""

class ConnectionTimeout(SomeComfortError):
    """SomeComfort Connection Timeout Error."""

class ConnectionError(SomeComfortError):
    """SomeComfort Connection Error."""

class AuthError(SomeComfortError):
    """SomeComfort Authentication Error."""

class NullCookieError(ConnectionError):
    """Login returned a null/empty auth cookie.

    Symptom of Honeywell's site being down or throttling — NOT bad
    credentials, so it subclasses ConnectionError (retryable) rather
    than AuthError (which triggers a reauth flow with no auto-retry).
    """

class APIError(SomeComfortError):
    """SomeComfort General API error."""

class APIRateLimited(SomeComfortError):
    """SomeComfort API Rate limited."""

class SessionTimedOut(SomeComfortError):
    """SomeComfort Session Timeout."""

class ServiceUnavailable(SomeComfortError):
    """SomeComfort Service Unavailable."""

class UnexpectedResponse(SomeComfortError):
    """SomeComfort responded with incorrect type."""

class UnauthorizedError(SomeComfortError):
    """Unauthorized response from SomeComfort."""
