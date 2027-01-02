import gc
import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Callable

import torch
from diffusers import AutoPipelineForText2Image
from diffusers import BitsAndBytesConfig as DiffusersBitsAndBytesConfig
from diffusers import (
    DiffusionPipeline,
    FluxPipeline,
    Krea2Pipeline,
    Krea2Transformer2DModel,
    QwenImage21Pipeline,
    QwenImage21Transformer2DModel,
    StableDiffusion3Pipeline,
)
from PIL import Image
from shared_constants import IMAGE_HEIGHT, IMAGE_WIDTH, ImageModel
from transformers import BitsAndBytesConfig as TransformersBitsAndBytesConfig
from transformers import Qwen3VLForConditionalGeneration, Qwen3VLModel

logger = logging.getLogger(__name__)

# TODO Image width and height should be parameter

NEGATIVE_PROMPT = (
    "frame, picture frame, border, deformed, glitch, blurry, signature++, signed, watermark, stamp"
)


def health_check():
    return torch.cuda.is_available()


@cache
def load_sd3(straight_to_gpu=True):

    logger.info("Loading the slow model from disk...")

    pipe = StableDiffusion3Pipeline.from_pretrained(
        "stabilityai/stable-diffusion-3-medium-diffusers", torch_dtype=torch.float16
    )

    logger.info("Loading the fast model from disk...")
    if straight_to_gpu:
        logger.info("Loading the model to GPU")
        pipe.to("cuda")

    pipe.set_progress_bar_config(disable=True)  # Disable tdqm

    return pipe


@cache
def load_flux_schnell(straight_to_gpu=True, model_path="./models/flux1schnell"):

    pipe = FluxPipeline.from_pretrained(model_path, torch_dtype=torch.bfloat16)
    # pipe.enable_model_cpu_offload()
    pipe.enable_sequential_cpu_offload()  # offloads modules to CPU on a submodule level (rather than model level)

    return pipe


def prompt_flux_schnell(pipe, prompt, negative_prompt=NEGATIVE_PROMPT):

    logger.info("Generating picture from prompt, using negative prompts")

    image = pipe(
        prompt,
        # negative_prompt=negative_prompt, # not supported
        guidance_scale=0.0,
        output_type="pil",
        num_inference_steps=4,
        max_sequence_length=256,
        width=960,
        height=688,
    ).images[0]

    image = image.resize((IMAGE_WIDTH, IMAGE_HEIGHT))  # ensure right resolution

    return image


# problem 960x688
def closest_divisible_by_16(value):
    return round(value / 16) * 16


def prompt_sd3(pipe, prompt, negative_prompt=NEGATIVE_PROMPT, width=960, height=680):

    logger.info("Generating picture from prompt, using negative prompts")

    image = pipe(
        prompt,
        negative_prompt=negative_prompt,
        num_inference_steps=28,
        guidance_scale=7.0,
        num_images_per_prompt=1,
        width=closest_divisible_by_16(width),
        height=closest_divisible_by_16(height),
    ).images[0]

    image = image.resize((width, height))  # ensure right resolution

    return image


@cache
def load_qwen_image_21_turbo(
    straight_to_gpu=True,
    model_id="Qwen/Qwen-Image-2.1-Turbo",
):
    logger.info(f"Loading {model_id} (4-bit NF4 text encoder + 4-bit NF4 transformer)...")

    device_map = {"": 0} if straight_to_gpu else "auto"

    text_encoder = Qwen3VLForConditionalGeneration.from_pretrained(
        model_id,
        subfolder="text_encoder",
        dtype=torch.bfloat16,
        quantization_config=TransformersBitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        ),
        device_map=device_map,
        token=False,
    )

    transformer = QwenImage21Transformer2DModel.from_pretrained(
        model_id,
        subfolder="transformer",
        dtype=torch.bfloat16,
        quantization_config=DiffusersBitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        ),
        device_map=device_map,
        token=False,
    )

    pipe = QwenImage21Pipeline.from_pretrained(
        model_id,
        text_encoder=text_encoder,
        transformer=transformer,
        dtype=torch.bfloat16,
        device_map="cuda" if straight_to_gpu else None,
        token=False,
    )

    pipe.set_progress_bar_config(disable=True)

    return pipe


QWEN_TARGET_GEN_SIDE = 1152


def _qwen_gen_dimensions(
    width: int, height: int, target_side: int = QWEN_TARGET_GEN_SIDE
) -> tuple[int, int]:
    """Scale targets to Qwen-Image-2.1's ~1 MP native sweet spot (e.g. 960x680 -> 1152x800,
    1600x1200 -> 1152x864), preserving aspect ratio and aligning to multiples of 32."""
    longest = max(width, height)
    if longest != target_side:
        scale = target_side / longest
        width = int(round(width * scale))
        height = int(round(height * scale))
    return (width // 32) * 32, (height // 32) * 32


def prompt_qwen_image_21_turbo(
    pipe,
    prompt,
    negative_prompt=NEGATIVE_PROMPT,
    width=960,
    height=680,
    seed=None,
    target_gen_side=QWEN_TARGET_GEN_SIDE,
):
    logger.info("Generating picture from prompt using Qwen-Image-2.1-Turbo")

    generator = torch.Generator("cpu").manual_seed(seed) if seed is not None else None
    gen_width, gen_height = _qwen_gen_dimensions(width, height, target_side=target_gen_side)

    image = pipe(
        prompt=prompt,
        width=gen_width,
        height=gen_height,
        use_kv_cache=True,
        generator=generator,
    ).images[0]

    if image.size != (width, height):
        image = image.resize((width, height), Image.Resampling.LANCZOS)

    return image


def prompt_qwen_image_21_turbo_many(
    pipe,
    prompt,
    n_images,
    negative_prompt=NEGATIVE_PROMPT,
    width=960,
    height=680,
    target_gen_side=QWEN_TARGET_GEN_SIDE,
):
    if n_images <= 1:
        return [
            prompt_qwen_image_21_turbo(
                pipe,
                prompt,
                negative_prompt=negative_prompt,
                width=width,
                height=height,
                target_gen_side=target_gen_side,
            )
            for _ in range(n_images)
        ]

    logger.info(f"Encoding prompt once and generating {n_images} images with Qwen-Image-2.1-Turbo")

    gen_width, gen_height = _qwen_gen_dimensions(width, height, target_side=target_gen_side)
    prompt_embeds, prompt_embeds_mask, *_ = pipe.encode_prompt(prompt=prompt, device="cuda")

    images = []
    for _ in range(n_images):
        image = pipe(
            prompt_embeds=prompt_embeds,
            prompt_embeds_mask=prompt_embeds_mask,
            width=gen_width,
            height=gen_height,
            use_kv_cache=True,
        ).images[0]

        if image.size != (width, height):
            image = image.resize((width, height), Image.Resampling.LANCZOS)

        images.append(image)

    return images


@cache
def load_krea2_turbo(
    straight_to_gpu=True,
    model_id=None,
):
    if model_id is None:
        local_dir = Path.home() / ".cache" / "huggingface" / "krea-2-turbo"
        model_id = str(local_dir) if local_dir.is_dir() else "krea/Krea-2-Turbo"
    logger.info(f"Loading {model_id} (4-bit NF4 text encoder + 4-bit NF4 transformer)...")

    device_map = {"": 0} if straight_to_gpu else "auto"

    text_encoder = Qwen3VLModel.from_pretrained(
        model_id,
        subfolder="text_encoder",
        dtype=torch.bfloat16,
        quantization_config=TransformersBitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        ),
        device_map=device_map,
    )

    transformer = Krea2Transformer2DModel.from_pretrained(
        model_id,
        subfolder="transformer",
        dtype=torch.bfloat16,
        quantization_config=DiffusersBitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        ),
        device_map=device_map,
    )

    pipe = Krea2Pipeline.from_pretrained(
        model_id,
        text_encoder=text_encoder,
        transformer=transformer,
        dtype=torch.bfloat16,
        device_map="cuda" if straight_to_gpu else None,
    )

    pipe.set_progress_bar_config(disable=True)

    return pipe


def prompt_krea2_turbo(
    pipe,
    prompt,
    negative_prompt=NEGATIVE_PROMPT,
    width=960,
    height=680,
    seed=None,
    target_gen_side=QWEN_TARGET_GEN_SIDE,
):
    logger.info("Generating picture from prompt using Krea-2-Turbo")

    generator = torch.Generator("cpu").manual_seed(seed) if seed is not None else None
    gen_width, gen_height = _qwen_gen_dimensions(width, height, target_side=target_gen_side)

    image = pipe(
        prompt=prompt,
        width=gen_width,
        height=gen_height,
        num_inference_steps=8,
        guidance_scale=0.0,
        generator=generator,
    ).images[0]

    if image.size != (width, height):
        image = image.resize((width, height), Image.Resampling.LANCZOS)

    return image


@dataclass(frozen=True)
class ImageModelSpec:
    load: Callable[..., Any]
    generate: Callable[..., Image.Image]
    generate_batch: Callable[..., list[Image.Image]] | None = None

    def generate_many(
        self,
        pipe: Any,
        prompt: str,
        n_images: int,
        width: int,
        height: int,
    ) -> list[Image.Image]:
        if self.generate_batch is not None:
            return self.generate_batch(pipe, prompt, n_images, width=width, height=height)
        return [self.generate(pipe, prompt, width=width, height=height) for _ in range(n_images)]


MODEL_REGISTRY: dict[ImageModel, ImageModelSpec] = {
    ImageModel.STABLE_DIFFUSION_3_5: ImageModelSpec(
        load=load_sd3,
        generate=prompt_sd3,
    ),
    ImageModel.QWEN_IMAGE_2_1_TURBO: ImageModelSpec(
        load=load_qwen_image_21_turbo,
        generate=prompt_qwen_image_21_turbo,
        generate_batch=prompt_qwen_image_21_turbo_many,
    ),
    ImageModel.KREA_2_TURBO: ImageModelSpec(
        load=load_krea2_turbo,
        generate=prompt_krea2_turbo,
    ),
}


def get_model_spec(image_model: ImageModel) -> ImageModelSpec:
    if image_model not in MODEL_REGISTRY:
        raise ValueError(f"Unsupported image model: {image_model}")
    return MODEL_REGISTRY[image_model]


def unload_pipeline(pipe: Any, load_func: Callable[..., Any] | None = None) -> None:
    if load_func is not None and hasattr(load_func, "cache_clear"):
        load_func.cache_clear()
    del pipe
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
