import os

# The tests answer with the offline fakes whatever .env chooses, so they never
# reach, or pay for, a real model. Set here, since pytest imports this package
# before its conftest, and so before the settings are first read.
os.environ["MODEL_PROVIDER"] = "fake"
# Fake embeddings score lower than OpenAI's, so tests keep the fake threshold
# even when a local .env was tuned for a real embedding model.
os.environ["ANSWER_MIN_SIMILARITY"] = "0.3"
