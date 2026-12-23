# OpenAI for embeddings and answers

Conversations embed with OpenAI's `text-embedding-3-small` at 1536 dimensions and answer with `gpt-5.4-mini`, both through OpenAI's public API (`https://api.openai.com/v1`), which keeps one vendor, one key and one contract for the whole pipeline. Documents and questions may be processed in any region OpenAI hosts them, on the condition that OpenAI does not train on them: API data is not used for training by default, OpenAI keeps it for up to 30 days for abuse monitoring, and answers are requested with `store: false`.

**Budget (decided for MVP):** there is no separate Organization spend cap in the app. Cost is bounded by `OPENAI_ANSWER_MAX_TOKENS` per answer, by the chosen models' prices, and by the vendor project's own usage limits (OpenAI project caps, or the equivalent on a compatible endpoint). Re-embedding the corpus with `text-embedding-3-small` is about $0.02 per million tokens. A hard dollar budget can be added later without changing the provider seam.

`MODEL_PROVIDER` has no default: a deployment must choose `openai` or, for development and tests, `fake`, so it can never answer with the fakes by mistake. The tests always use the fakes, so they run offline and cost nothing.

## OpenAI-compatible endpoints

`OPENAI_BASE_URL` may point at another host that speaks the same HTTP shapes (embeddings and chat completions), for example OpenAI's EU endpoint or, for local smoke only, Google's Gemini OpenAI-compatible API. Production remains OpenAI's public API unless residency requires the EU endpoint.

Compatible hosts are not full OpenAI substitutes:

- Answers send `store: false` only to `api.openai.com`. Other hosts that reject the field omit it; their own retention rules apply and must be acceptable for the Organization's Documents.
- Some hosts omit `index` on embedding items; the provider then keeps response order.
- Changing the embedding model or `EMBEDDING_DIMENSIONS` (including when pointing at a compatible host) means choosing `ANSWER_MIN_SIMILARITY` again with `python -m app.similarity_report`, and re-indexing with `python -m app.index_documents` (run on every deployment via `scripts/prestart.sh`).

## Considered Options

- Claude for answers with Voyage AI for embeddings: two vendors and two keys for no gain the Organization asked for.
- Claude and an embedding model on AWS Bedrock: the strongest control over region, but no residency rule requires it, and it brings an AWS account to run.
- Self-hosted open-weight models: Documents would never leave the network, but no rule requires that either, and it brings servers to run and weaker answers.

## Consequences

- Changing the embedding model, or `EMBEDDING_DIMENSIONS`, embeds every Document again: `indexed_with` names the model, and `python -m app.index_documents`, run on every deployment, finds the Documents indexed another way.
- `ANSWER_MIN_SIMILARITY` depends on the embedding model and is chosen again with it, using `python -m app.similarity_report`. For production OpenAI `text-embedding-3-small` the default remains `0.3` until the Organization's own corpus is measured. Against sample Holiday-policy Markdown and handbook PDF with `gemini-embedding-001` (OpenAI-compatible smoke), answered questions scored at least ~0.77 and refused questions at most ~0.47, so set `ANSWER_MIN_SIMILARITY=0.55` when using that embedding model.
- Data residency in the EU only, if it is ever required, is OpenAI's EU endpoint set as `OPENAI_BASE_URL`, on a project created for it.
- Spend control for MVP is vendor project limits plus `OPENAI_ANSWER_MAX_TOKENS`; the app does not enforce a dollar cap.
