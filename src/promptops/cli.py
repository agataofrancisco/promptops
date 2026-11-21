"""Command-line entry point for the PromptOps API."""

import uvicorn


def main() -> None:
    """Run the local PromptOps API server."""

    uvicorn.run("promptops.main:app", host="127.0.0.1", port=8000)
