# OpenAI for embeddings and answers

Conversations embed with OpenAI's `text-embedding-3-small` at 1536 dimensions and answer with `gpt-5.4-mini`, both through OpenAI's public API, which keeps one vendor, one key and one contract for the whole pipeline. Documents and questions may be processed in any region OpenAI hosts them, on the condition that OpenAI does not train on them: API data is not used for training by default, OpenAI keeps it for up to 30 days for abuse monitoring, and answers are requested with `store: false`. No budget is set yet; `OPENAI_ANSWER_MAX_TOKENS` bounds what a single answer can cost, and the models are cheap enough that a small library costs a few dollars a month (embedding the corpus again at $0.02 per million tokens).

`MODEL_PROVIDER` has no default: a deployment must choose `openai` or, for development and tests, `fake`, so it can never answer with the fakes by mistake. The tests always use the fakes, so they run offline and cost nothing.

## Considered Options

- Claude for answers with Voyage AI for embeddings: two vendors and two keys for no gain the Organization asked for.
- Claude and an embedding model on AWS Bedrock: the strongest control over region, but no residency rule requires it, and it brings an AWS account to run.
- Self-hosted open-weight models: Documents would never leave the network, but no rule requires that either, and it brings servers to run and weaker answers.

## Consequences

- Changing the embedding model, or `EMBEDDING_DIMENSIONS`, embeds every Document again: `indexed_with` names the model, and `python -m app.index_documents`, run on every deployment, finds the Documents indexed another way.
- `ANSWER_MIN_SIMILARITY` depends on the embedding model and is chosen again with it, using `python -m app.similarity_report`.
- Data residency in the EU only, if it is ever required, is OpenAI's EU endpoint set as `OPENAI_BASE_URL`, on a project created for it.
- The budget is still to be decided; until then no spending cap is enforced in the app, only OpenAI's own project limits.
