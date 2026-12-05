from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from common import config


def allow_application_origin(app: FastAPI) -> None:
    """Browser CORS policy: only the ClearDoc web origin may read API responses.

    Behind the local gateway the frontend and APIs share one origin, so this
    matters once the frontend is hosted separately (for example on Vercel).
    CORS only controls browser access; session ownership and the Origin check
    on mutations still authorize every request.
    """
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.PUBLIC_ORIGIN],
        allow_credentials=True,  # The session is an HttpOnly cookie.
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
        max_age=600,
    )
