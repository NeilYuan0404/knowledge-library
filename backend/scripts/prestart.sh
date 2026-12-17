#! /usr/bin/env bash

set -e
set -x

# Run migrations
alembic upgrade head

# Create initial data in DB
python app/initial_data.py

# Index the Markdown Documents that need it, such as those published before
# Documents were indexed or before the embedding model changed. A provider
# outage should not stop a deployment: the Documents stay readable, and the
# next run indexes what this one could not.
python -m app.index_documents || echo "WARNING: some Documents could not be indexed; run python -m app.index_documents again" >&2
