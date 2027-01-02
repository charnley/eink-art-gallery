# Image Generation Models

The gallery supports three open-weight image generation models via the `ImageModel` enum (`services/shared/src/shared_constants/__init__.py`). Each model has its own strengths, quantization setup for an RTX 4090 (24 GB VRAM), and tailored LLM system prompt in `assets/`.

## Quick Comparison (RTX 4090, 24 GB VRAM)

| `ImageModel` enum value | Hugging Face Repo | Quantization / Static VRAM | Speed (`960×680` B/W) | Native Gen Size | Negative Prompt / CFG | Base System Prompt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`Krea2Turbo`** *(default)* | `krea/Krea-2-Turbo` (gated) | 4-bit NF4 text encoder + 4-bit NF4 transformer (~9.9 GB) | ~8.0 s / image (8 steps) | ~1 MP (`1152×800`, resized) | No (`guidance_scale=0.0`) | `assets/prompt_system_krea2.txt` |
| **`QwenImage2.1Turbo`** | `Qwen/Qwen-Image-2.1-Turbo` | 4-bit NF4 text encoder + 4-bit NF4 transformer (~10.7 GB) | ~3.0–4.7 s / image (4 steps) | ~1 MP (`1152×800`, resized) | No (`true_cfg_scale=1.0`) | `assets/prompt_system_qwen.txt` |
| **`StableDiffusion3.5`** | `stabilityai/stable-diffusion-3.5-large-turbo` | 4-bit NF4 transformer (~11 GB) | ~3.0 s / image (4 steps) | Target display size | Yes (`NEGATIVE_PROMPT`) | `assets/prompt_system_sd3.txt` |

> All models share the global Hugging Face cache at `~/.cache/huggingface` (Krea-2-Turbo loads from `~/.cache/huggingface/krea-2-turbo` when downloaded via `make download-krea2`).

---

## When to Use Each Model

### 1. `Krea2Turbo` (`krea/Krea-2-Turbo`) — Best for Fine-Art, Printmaking & Abstract Gallery Pieces
- **Strengths:**
  - Highest stylistic diversity and tactile authenticity for contemporary fine-art gallery displays.
  - Excels at traditional printmaking and ink media: copperplate etching, stippling, woodblock/linocut, sumi-e brushwork, ink wash, scratchboard, Micrographia scientific plates, and architectural pen studies.
  - Understands abstract, conceptual, and artist-inspired aesthetics (e.g., seismogram linework, Jay DeFeo, Andrew Read, Norman Ackroyd, Hugh Ferriss, Agnes Cecile, Jon Klassen, Zhang Daqian) without falling into generic "AI illustration" gloss.
- **Trade-offs:**
  - Slower than the 4-step turbo models (~8 s/image at 8 steps).
  - Prompts containing words like `"dark"` or `"somber"` produce genuinely nocturnal compositions (80–95% black) that can crush under 1-bit Atkinson dithering unless anchored on bright white paper.
  - Avoid requesting text labels or callouts (e.g., `"labeled components"`), which can produce garbled text.
- **Prompt style (`assets/prompt_system_krea2.txt`):**
  - 2–3 evocative sentences of positive natural-language prose naming the fine-art medium/artist inspiration, bright open white paper negative space, and tactile mark-making. No negative words or `+/++` tag weights.
- **Use when:** You want museum/gallery-grade B/W, B/W/Red, or painterly Color art with genuine printmaking texture, expressive brushwork, or abstract/surreal variety.

### 2. `QwenImage2.1Turbo` (`Qwen/Qwen-Image-2.1-Turbo`) — Best for Fast, Clean Graphic Art, Typography & Strict Prompt Adherence
- **Strengths:**
  - Very fast (~3.0–4.7 s/image in 4 steps, with prompt-embedding reuse across multi-image prompts).
  - Strongest instruction following and spatial layout adherence (via its Qwen3-VL vision-language encoder).
  - Best choice whenever a theme involves **explicit text, typography, posters, or clean graphic/architectural compositions** and crisp 3-color B/W/Red or 6-color flat separation.
- **Trade-offs:**
  - Narrower fine-art and niche artist-style vocabulary than Krea-2-Turbo; many experimental or obscure artist prompts collapse toward cleaner modern digital illustration.
  - Runs at `CFG=1.0`, so negative phrasing (e.g., `"no dark shadows"`) injects those dark tokens directly into the image.
- **Prompt style (`assets/prompt_system_qwen.txt`):**
  - 3–4 structured sentences of cohesive positive prose: explicitly anchor the pure bright white paper background first, walk spatially through the composition, and describe bright flat even lighting. Never use negative words or tag lists.
- **Use when:** You want fast batch refills, crisp graphic/editorial compositions, reliable 3-color B/W/Red separation, or clean typography/text rendering.

### 3. `StableDiffusion3.5` (`stabilityai/stable-diffusion-3.5-large-turbo`) — Best for Fast Legacy Tag-Style & Classic SD Artist Prompts
- **Strengths:**
  - Fastest generation (~3.0 s/image) and supports explicit `NEGATIVE_PROMPT` guidance.
  - Broad classic SD artist/style knowledge when prompted with concise comma-separated style tags (e.g., `assets/prompts_sd3_bw.txt`, `assets/prompts_sd3_red.txt`, `assets/prompts_sd3_color.txt`).
- **Trade-offs:**
  - Older generation compared to Krea-2-Turbo and Qwen-Image-2.1-Turbo; weaker spatial composition, anatomy, and complex scene understanding.
- **Prompt style (`assets/prompt_system_sd3.txt`):**
  - Concise comma-separated medium, style, mood, composition, and artist descriptors.
- **Use when:** Re-running legacy SD3 prompt lists (`make fill-default-themes`), needing classic SD3 artist aesthetics, or maximizing raw throughput.

---

## Usage

When generating prompts via `desktop_server.refill` or `desktop_server.generate_prompts`, omitting `--system-prompt` automatically selects the matching `assets/prompt_system_*.txt` file for `--image-model`:

```bash
# Automatically uses assets/prompt_system_krea2.txt
make refill-all refill_server=http://192.168.1.101:8090 image_model=Krea2Turbo

# Automatically uses assets/prompt_system_qwen.txt
make refill-all refill_server=http://192.168.1.101:8090 image_model=QwenImage2.1Turbo

# Automatically uses assets/prompt_system_sd3.txt
make refill-all refill_server=http://192.168.1.101:8090 image_model=StableDiffusion3.5

# Override with a custom system prompt anytime
make refill-prompts refill_server=http://192.168.1.101:8090 theme="nordic winter" image_model=Krea2Turbo system_prompt=/path/to/custom.txt
```

### Downloading `Krea2Turbo` (Gated Model)
1. Accept the license at <https://huggingface.co/krea/Krea-2-Turbo> and authenticate with `make login` in `services/desktop_server/`.
2. Download sequentially with rate limiting (avoids WSL2/SSD saturation and skips the duplicate `turbo.safetensors`):
   ```bash
   cd services/desktop_server
   make download-krea2
   ```
