import logging
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import requests
from shared_constants import ImageModel

logger = logging.getLogger(__name__)

_HF_HOME = Path(os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface")))
_DEFAULT_LLAMA_MODELS_DIR = _HF_HOME / "llama"

DEFAULT_MODEL = "Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002"
LLAMA_BASE_URL = os.environ.get("LLAMA_BASE_URL", "http://127.0.0.1:9931")
DEFAULT_LLAMA_BIN = os.environ.get(
    "LLAMA_BIN", shutil.which("llama") or str(Path.home() / ".local/bin/llama")
)
DEFAULT_MODEL_PATH = Path(
    os.environ.get(
        "LLAMA_MODEL_PATH",
        str(
            _DEFAULT_LLAMA_MODELS_DIR / "UD-IQ4_XS" / "Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf"
        ),
    )
)
DEFAULT_DRAFT_MODEL_PATH = Path(
    os.environ.get(
        "LLAMA_DRAFT_MODEL_PATH",
        str(_DEFAULT_LLAMA_MODELS_DIR / "MTP" / "mtp-Qwen4-35B-A3B-Q4_K.gguf"),
    )
)


def _is_llama_ready(base_url: str = LLAMA_BASE_URL, model: str | None = None) -> bool:
    try:
        response = requests.get(f"{base_url.rstrip('/')}/v1/models", timeout=2)
        if response.status_code != 200:
            return False
        models = response.json().get("data", [])
        if not models:
            return False
        for entry in models:
            if model and entry.get("id") != model:
                continue
            status = entry.get("status")
            if isinstance(status, dict):
                if status.get("value") == "loaded":
                    return True
            else:
                return True
        return False
    except (requests.RequestException, ValueError):
        return False


def _build_llama_serve_cmd(
    model_path: Path,
    draft_model_path: Path | None = None,
    base_url: str = LLAMA_BASE_URL,
    llama_bin: str = DEFAULT_LLAMA_BIN,
) -> list[str]:
    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = str(parsed.port or 9931)

    cmd = [
        llama_bin,
        "serve",
        "-m",
        str(model_path),
    ]
    if draft_model_path is not None and draft_model_path.is_file():
        cmd.extend(["-md", str(draft_model_path)])

    cmd.extend(
        [
            "--fit",
            "off",
            "-ngl",
            "99",
            "--n-cpu-moe",
            "10",
            "--moe-cache-mib",
            "4096",
            "--moe-cache-cpu-share",
            "0.0",
            "-ot",
            "per_layer_token_embd=CPU",
            "--spec-type",
            "draft-mtp",
            "--spec-draft-n-max",
            "2",
            "-t",
            "6",
            "-np",
            "1",
            "-fa",
            "on",
            "-c",
            "32768",
            "--host",
            host,
            "--port",
            port,
        ]
    )
    return cmd


def start_llama(
    model: str = DEFAULT_MODEL,
    model_path: Path | None = None,
    draft_model_path: Path | None = None,
    base_url: str = LLAMA_BASE_URL,
    llama_bin: str = DEFAULT_LLAMA_BIN,
    startup_timeout: int = 300,
) -> subprocess.Popen | None:
    if _is_llama_ready(base_url=base_url, model=model):
        logger.info("llama.cpp server already running with model ready, skipping start")
        return None

    resolved_model_path = model_path or DEFAULT_MODEL_PATH
    resolved_draft_path = (
        draft_model_path if draft_model_path is not None else DEFAULT_DRAFT_MODEL_PATH
    )

    if not resolved_model_path.is_file():
        raise FileNotFoundError(
            f"GGUF model file not found: {resolved_model_path}. "
            "Set --model-path / LLAMA_MODEL_PATH or run 'make download-qwen4'."
        )

    if not Path(llama_bin).is_file() and not shutil.which(llama_bin):
        raise FileNotFoundError(
            f"llama binary not found: {llama_bin}. Set LLAMA_BIN or install llama.cpp."
        )

    cmd = _build_llama_serve_cmd(
        model_path=resolved_model_path,
        draft_model_path=resolved_draft_path,
        base_url=base_url,
        llama_bin=llama_bin,
    )

    logger.info(f"Starting llama.cpp server: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for _ in range(startup_timeout):
        if proc.poll() is not None:
            raise RuntimeError(f"llama.cpp server exited unexpectedly with code {proc.returncode}")
        if _is_llama_ready(base_url=base_url, model=model):
            logger.info("llama.cpp server ready")
            return proc
        time.sleep(1)

    stop_llama(proc, llama_bin=llama_bin)
    raise RuntimeError("llama.cpp server did not become ready in time")


def stop_llama(proc: subprocess.Popen | None, llama_bin: str = DEFAULT_LLAMA_BIN) -> None:
    if proc is None:
        return

    logger.info("Stopping llama.cpp server and releasing GPU memory...")
    proc.terminate()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()

    try:
        subprocess.run(
            [llama_bin, "service", "stop"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
    except Exception as e:
        logger.warning(f"Failed to stop llama background service: {e}")

    logger.info("llama.cpp server stopped")


@contextmanager
def llama_session(
    model: str = DEFAULT_MODEL,
    model_path: Path | None = None,
    draft_model_path: Path | None = None,
    base_url: str = LLAMA_BASE_URL,
    llama_bin: str = DEFAULT_LLAMA_BIN,
):
    proc = start_llama(
        model=model,
        model_path=model_path,
        draft_model_path=draft_model_path,
        base_url=base_url,
        llama_bin=llama_bin,
    )
    try:
        yield
    finally:
        stop_llama(proc, llama_bin=llama_bin)


def _clean_prompt_lines(raw: str) -> list[str]:
    """Parse one-per-line LLM output, dropping blank lines and short preamble headers."""
    prompts: list[str] = []
    for line in raw.splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-*•])\s+", "", line).strip()
        if not line:
            continue
        if line.endswith(":") or len(line.split()) < 5:
            logger.debug(f"Skipping non-prompt header line: {line!r}")
            continue
        prompts.append(line)
    return prompts


def generate_prompts_for_theme(
    theme: str,
    count: int,
    color_range: str,
    system_prompt: str,
    task_template: str,
    model: str = DEFAULT_MODEL,
    base_url: str = LLAMA_BASE_URL,
) -> list[str]:
    """Generate `count` image generation prompts for a single theme/style string."""

    user_message = task_template.format(n=count, theme=theme, color_range=color_range)

    logger.debug(f"Querying {model} for theme: {theme!r} color_range: {color_range!r}")

    response = requests.post(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
        },
        timeout=300,
    )
    response.raise_for_status()
    message = response.json()["choices"][0]["message"]

    thinking = message.get("reasoning_content")
    if thinking:
        logger.info(f"<think> {thinking} </think>")

    raw = message.get("content") or ""
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
    prompts = _clean_prompt_lines(raw)

    logger.info(f"Got {len(prompts)} prompts for theme: {theme!r}")

    return prompts


def generate_prompts_for_themes(
    themes: list[str],
    count: int,
    color_range: str,
    system_prompt: str,
    task_template: str,
    model: str = DEFAULT_MODEL,
    base_url: str = LLAMA_BASE_URL,
) -> list[str]:
    """Generate `count` prompts for each theme, returning a flat list."""

    all_prompts = []

    for theme in themes:
        prompts = generate_prompts_for_theme(
            theme,
            count,
            color_range=color_range,
            system_prompt=system_prompt,
            task_template=task_template,
            model=model,
            base_url=base_url,
        )
        all_prompts.extend(prompts)

    return all_prompts


ASSETS_DIR = Path(__file__).resolve().parents[5] / "assets"


def default_system_prompt_path(image_model: ImageModel) -> Path:
    """Return the default assets/prompt_system_*.txt file for a given ImageModel."""
    return ASSETS_DIR / image_model.prompt_system_filename
