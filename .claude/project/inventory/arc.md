# VT ARC (researched 2026-12-15)

Facts checked against ARC docs (https://www.docs.arc.vt.edu). Re-check before relying on them; ARC changes models and partitions on its own schedule.

- **GPUs:** no B300. Top GPU is B200-180G (Owl). Also H200 and A100 (TinkerCliffs), L40S, A30, V100, T4 (Falcon).
- **Hosted LLM API:** `https://llm-api.arc.vt.edu/api/v1/`, OpenAI-compatible, free personal key from llm.arc.vt.edu for any VT student, faculty or staff. No ARC allocation needed. VPN or eduroam required.
  - Vision models: DeepSeek-V4.1-Flash (documented image input); GLM-5.3 (vision unverified). Qwen3-VL and MiniCPM-V are not hosted.
  - Models get swapped without notice, so readings from it are not reproducible over time.
  - Limits: 10 concurrent requests per model, 8,000 max tokens per non-streaming request.
  - Approved for sensitive data, but maybe not ITAR/DFARS. All interactions logged.
- **Self-hosted llama-server or vLLM:** allowed as a Slurm job (`module load llama.cpp`). Reached by SSH tunnel; node, port and key change every job. Needs a PI allocation. Idle jobs are against policy.
- **Open OnDemand "LLMs via Open OnDemand" app:** llama.cpp with an OpenAI API and per-user key, 5-day max, ends after 1 hour idle. Whether it loads a vision model with its mmproj file is unverified.
