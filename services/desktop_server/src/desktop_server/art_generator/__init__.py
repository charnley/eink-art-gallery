import gc
import logging
from dataclasses import dataclass
from functools import cache
from typing import Any, Callable

import torch
from diffusers import AutoPipelineForText2Image
from diffusers import BitsAndBytesConfig as DiffusersBitsAndBytesConfig
from diffusers import (
    DiffusionPipeline,
    FluxPipeline,
    QwenImage21Pipeline,
    QwenImage21Transformer2DModel,
    StableDiffusion3Pipeline,
)
from PIL import Image
from shared_constants import IMAGE_HEIGHT, IMAGE_WIDTH, ImageModel
from transformers import BitsAndBytesConfig as TransformersBitsAndBytesConfig
from transformers import Qwen3VLForConditionalGeneration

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


def prompt_qwen_image_21_turbo(
    pipe,
    prompt,
    negative_prompt=NEGATIVE_PROMPT,
    width=960,
    height=680,
    seed=None,
):
    logger.info("Generating picture from prompt using Qwen-Image-2.1-Turbo")

    generator = torch.Generator("cpu").manual_seed(seed) if seed is not None else None

    gen_width = (width // 32) * 32
    gen_height = (height // 32) * 32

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


@dataclass(frozen=True)
class ImageModelSpec:
    load: Callable[..., Any]
    generate: Callable[..., Image.Image]


MODEL_REGISTRY: dict[ImageModel, ImageModelSpec] = {
    ImageModel.STABLE_DIFFUSION_3_5: ImageModelSpec(
        load=load_sd3,
        generate=prompt_sd3,
    ),
    ImageModel.QWEN_IMAGE_2_1_TURBO: ImageModelSpec(
        load=load_qwen_image_21_turbo,
        generate=prompt_qwen_image_21_turbo,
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
