"""
Index every Document that needs it: those published before Documents, or
uploads, were indexed, and all of them after the embedding model or the
chunking changes.
Safe to run again at any time; it exits with 1 if any Document could not be
indexed, which another run will retry.

    python -m app.index_documents
"""

import logging
import sys

from sqlmodel import Session

from app import indexing
from app.core.db import engine
from app.embeddings import configured_provider

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def main() -> int:
    embedder = configured_provider()
    logger.info("Indexing Documents with %s", embedder.model)
    with Session(engine) as session:
        report = indexing.index_pending(session, embedder=embedder)
    logger.info(
        "Indexed %d Documents; %d could not be indexed",
        len(report.indexed),
        len(report.failed),
    )
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
