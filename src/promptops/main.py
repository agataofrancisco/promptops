"""FastAPI application entry point."""

from fastapi import FastAPI

from promptops import __version__

app = FastAPI(title="PromptOps", version=__version__)


@app.get("/health")
def health() -> dict[str, str]:
    """Return stable, non-sensitive service health metadata."""

    return {"service": "promptops", "status": "ok", "version": __version__}
