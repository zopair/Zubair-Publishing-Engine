# Kaggle as a GPU worker: the policy finding

Read on 2026-12-21 from Kaggle's own pages. Reported plainly, because it changes
the design.

## What Kaggle says

1. **The API is the documented path.** Kaggle's GPU guide: "Consider using the
   Kaggle-API to avoid interactive sessions entirely. With the Kaggle API you
   can push a new version of your notebook without ever opening up an
   interactive session in the Notebook editor."
   https://www.kaggle.com/docs/efficient-gpu-usage
2. **The quota is real but not fixed.** Same page: "You can use up to a quota
   limit per week of GPU. The quota resets weekly and is 30 hours or sometimes
   higher depending on demand and resources." A product update calls it a
   floating quota that resets weekly.
   https://www.kaggle.com/discussions/product-feedback/173129
3. **The AUP forbids abusing the resources**, listing "activity unrelated to ML
   data science" and "server farming". https://www.kaggle.com/aup
4. **Kaggle staff state the boundary explicitly.** In a product update on queue
   times: "non-data-science workloads (such as general service hosting, LLM
   endpoints, compute farming, **image generation services**, or other) aren't an
   appropriate fit for Kaggle's no-cost compute and may be stopped or result in
   account action so we can preserve capacity for ML and data science work."
   https://www.kaggle.com/discussions/product-feedback/766456
5. Terms of Use: personal, non-commercial, internal use; no crawling or
   scraping; no cryptomining. https://www.kaggle.com/terms

## What that means here

A video-generation backend for an app **is** an image/video generation service.
Pushing a kernel through the API is a documented mechanism, but using it as the
always-on render backend for this studio falls inside the activity Kaggle names
as not appropriate, with a stated risk of account action.

So the Kaggle driver ships **implemented but disabled** (`ZVS_ENABLE_KAGGLE=1`
required, and the reason is shown in the UI). It is not the default and nothing
in the product depends on it.

## What is used instead

- `local-stub`: the CPU composer, always available.
- `http-worker`: a GPU box you control running `python -m zvs.worker_server`.
  Any free-tier or owned GPU host that permits background compute plugs in here
  without touching the interface.
- `colab`: manual only. Colab has no supported API for automated runs.

The adapter exists so this decision can change without touching the bot, the
Mini App or the queue.
