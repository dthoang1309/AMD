"""Domain outcomes that handlers raise; the HTTP layer maps them to status codes."""


class JobError(Exception):
    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(JobError):
    status_code = 404


class Expired(JobError):
    status_code = 410


class Conflict(JobError):
    status_code = 409


class Invalid(JobError):
    """A well-formed request that breaks a business rule (HTTP 422)."""
    status_code = 422


class Unavailable(JobError):
    status_code = 503
