"""Starts the uvicorn command line in a child process. It must not import the app itself: uvicorn
imports the app after it has configured its logging, as in the Dockerfile."""


def run_uvicorn_cli(log_path: str, argv: list[str]) -> None:
    """Runs the uvicorn command line, as `python -m uvicorn` does; output goes to a file."""
    import os
    import sys

    import uvicorn

    fd = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    os.dup2(fd, 1)
    os.dup2(fd, 2)
    sys.argv = ["uvicorn", *argv]
    uvicorn.main()
