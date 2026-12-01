# Source this file before running GITCG with the project-local Qoder bridge.
#
#   source scripts/qoder_env.sh
#   python -m scripts.probe_llm
#   python -m skillloop.run --group llm_empty --stages timmie --seeds 11,12 \
#       --workers "$GITCG_QODER_WORKERS" --model DeepSeek-Flash
#
# The in-game effort stays "none" (Qoder reports it accepts this value); use
# scripts.extract_skills (which requests high) or tools/qoder/evolve.mjs for the
# high-effort self-evolution work.

export GITCG_LLM_BASE_URL=${GITCG_LLM_BASE_URL:-http://127.0.0.1:8791/v1}
export GITCG_LLM_API_KEY=${GITCG_LLM_API_KEY:-local-only}
export GITCG_LLM_MODEL=${GITCG_LLM_MODEL:-DeepSeek-Flash}
export GITCG_LLM_PROVIDER=${GITCG_LLM_PROVIDER:-qoder_sdk}
export GITCG_LLM_SUPPORTS_TEMPERATURE=${GITCG_LLM_SUPPORTS_TEMPERATURE:-0}
export GITCG_LLM_TIMEOUT=${GITCG_LLM_TIMEOUT:-240}
export GITCG_LLM_REASONING=${GITCG_LLM_REASONING:-none}
export GITCG_QODER_WORKERS=${GITCG_QODER_WORKERS:-8}
# Gate/parked worker cap: Qoder bridge allows 8 concurrent localhost requests.
export GITCG_LLM_WORKER_CAP=${GITCG_LLM_WORKER_CAP:-8}
export OMP_NUM_THREADS=${OMP_NUM_THREADS:-1}
