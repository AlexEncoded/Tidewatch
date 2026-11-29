"""Command-line entry point for the background worker process."""

import logging
import os

from ..composition.worker import run_worker


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    run_worker()
