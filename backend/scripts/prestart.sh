#! /usr/bin/env bash

set -e
set -x

# Run migrations
alembic upgrade head

# Create initial data in DB
python app/initial_data.py

# Index the Markdown Documents that need it, such as those published before
# Documents were indexed or before the embedding model changed
python -m app.index_documents
