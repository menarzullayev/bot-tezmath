class InvalidCredentialsError(Exception):
    """Username or password is wrong."""


class InvalidTokenError(Exception):
    """Bearer token is missing, malformed, expired or badly signed."""
