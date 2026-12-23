"""config - explicit settings and defaults for the OCR pipeline.

Pure configuration: typed defaults only. No I/O, no processing logic.
The front-end overrides these values; every other module reads them.
Configuration is explicit and surfaced - nothing inferred.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# Shared system prompt - fed to BOTH the back-end and the judge (independence
# comes from using a different model, not different instructions).
SYSTEM_PROMPT = (
    # Same words the model bench calibrated the confidence cutoffs on (tools/bench.py);
    # changing them means re-running the bench.
    'Read the main number on the digital display, the one with the largest digits. Faint segments are switched off: '
    'ignore them. Answer as JSON: {"reading": "<number>"}.'
)

SamplingMethod = Literal["laplacian", "first_frame"]
FilterName = Literal["unfiltered", "greyscale", "contrast", "black_and_white", "adaptive"]
SwapMode = Literal["auto", "manual"]
Backend = Literal["local", "endpoint"]

# Models the bundled llama-server can run: name -> (folder in models_dir, weights, vision projector).
# The same files the model bench calibrated (tools/bench.py).
LOCAL_MODELS = {
    "qwen3.5-9b": ("Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q6_K.gguf", "mmproj-F16.gguf"),
    "qwen3-vl-8b": ("Qwen3-VL-8B-Instruct-GGUF", "Qwen3VL-8B-Instruct-Q8_0.gguf",
                    "mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"),
    "glm-4.6v-flash": ("GLM-4.6V-Flash-GGUF", "GLM-4.6V-Flash-Q4_K_M.gguf", "mmproj-GLM-4.6V-Flash-Q8_0.gguf"),
}
# Where the model manager downloads them: name -> (Hugging Face repo, pinned commit).
# Pinned so a re-download gets the exact files the bench calibrated.
MODEL_SOURCES = {
    "qwen3.5-9b": ("unsloth/Qwen3.5-9B-GGUF", "3885219b6810b007914f3a7950a8d1b469d598a5"),
    "qwen3-vl-8b": ("Qwen/Qwen3-VL-8B-Instruct-GGUF", "f982a07559d4a2f6c8744d840bf6fccab30eea96"),
    "glm-4.6v-flash": ("ggml-org/GLM-4.6V-Flash-GGUF", "8166025cb5d128bdeec59e03d624e5bf07295139"),
}
# Flag a local read whose confidence is below this. From the masked bench (tools/bench.py).
# Models left out read at ~1.0 even when wrong, so only the judge can catch their misreads.
CONFIDENCE_CUTOFFS = {"qwen3.5-9b": 0.9}
Interpolation = Literal["nearest", "linear", "cubic"]
AdaptiveMethod = Literal["mean", "gaussian"]


@dataclass
class FilterParams:
    """Per-filter knobs. Defaults are sane starting points, tuned on real frames.

    Upscaling is adaptive + capped: small crops are enlarged toward a target to
    aid the reader, large frames are left alone or clamped, so a filter never
    explodes a frame past the model's context (which yields empty reads). Sizes
    are long-side pixels.
    """
    upscale_target_long_side: int = 1280   # enlarge small crops toward this
    upscale_max_long_side: int = 1920      # hard ceiling (>this -> empty reads observed)
    upscale_max_factor: float = 4.0        # cap interpolation on tiny crops
    interpolation: Interpolation = "cubic"
    # binary filter: None -> Otsu auto-threshold; else a fixed 0-255 cutoff
    binary_threshold: int | None = None
    # adaptive filter
    adaptive_method: AdaptiveMethod = "gaussian"
    adaptive_block_size: int = 31  # must be odd
    adaptive_c: int = 5
    # contrast filter (CLAHE)
    contrast_clip_limit: float = 2.0
    contrast_tile_grid: int = 8


@dataclass
class ValidationConfig:
    """Master toggle + independent per-check toggles (multi-select; no 'both')."""
    enabled: bool = True            # master switch for the whole post-pass
    format_check: bool = True
    range_check: bool = False       # OFF until real physical bounds are supplied
    temporal_check: bool = True
    judge: bool = True              # AI judge ON by default (doubles the read passes)
    # range check (hard bounds, in reading units)
    range_min: float | None = None
    range_max: float | None = None
    # temporal check (modified z-score over a rolling window; FLAG only)
    temporal_window: int = 5        # neighbours considered, including self
    temporal_cutoff: float = 3.5
    # judge serving
    judge_swap_mode: SwapMode = "auto"


@dataclass
class Config:
    """Top-level explicit settings for a single pipeline run."""
    # --- sampling ---
    samples_per_second: float = 1.0
    sampling_method: SamplingMethod = "laplacian"

    # --- filtering ---
    filter_name: FilterName = "unfiltered"  # the bench calibrated confidence on unfiltered frames
    filter_params: FilterParams = field(default_factory=FilterParams)
    # Long side the frame is shrunk to before it is saved and read; 0 = full size. Bench 2026-12-20 on
    # 1,915 validated frames: 1024 changed 3 reads vs full size, all flagged at the 0.9 cutoff; 768
    # changed 3 with 1 unflagged; below 768 confidence stops catching them.
    frame_long_side: int = 1024

    # --- reading / format ---
    format_mask: str = "NN.N"
    allow_negative: bool = False
    system_prompt: str = SYSTEM_PROMPT

    # --- back-end: "local" = bundled llama-server, "endpoint" = any OpenAI-compatible URL ---
    backend: Backend = "local"
    models_dir: str = "models"          # relative names resolve against the app folder
    local_reader: str = "qwen3.5-9b"
    local_judge: str = "glm-4.6v-flash"  # different lineage from the reader
    # --- endpoint (LM Studio or hosted) ---
    api_key: str = ""
    base_url: str = "http://127.0.0.1:1234/v1"
    backend_model_id: str = "qwen/qwen3-vl-4b"
    judge_model_id: str = "minicpm-v-4_5"

    # --- deterministic decoding ---
    temperature: float = 0.0
    top_k: int = 1

    # --- validation ---
    validation: ValidationConfig = field(default_factory=ValidationConfig)

    # --- paths ---
    # Single output root. Relative names are resolved against the project
    # root by the interfacing module (see _outputs_root), so the location does
    # not depend on the launch directory. Each run gets its
    # own folder there.
    outputs_dir: str = "Outputs"
