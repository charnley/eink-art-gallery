import logging
from collections import defaultdict

from desktop_server import cli_utils
from desktop_server.art_generator import get_model_spec, unload_pipeline
from desktop_server.canvas_client import get_prompts_missing_images, upload_images
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)
from shared_constants import ImageModel, WaveshareDisplay

logger = logging.getLogger(__name__)


def _group_prompts_by_model(
    prompts: list[dict],
    allowed_models: set[ImageModel] | None = None,
) -> dict[ImageModel, list[dict]]:
    queues: dict[ImageModel, list[dict]] = defaultdict(list)

    for prompt in prompts:
        raw_model = prompt.get("image_model")
        try:
            image_model = ImageModel(raw_model)
        except ValueError:
            logger.warning(
                f"Skipping prompt '{prompt.get('id', '?')[:10]}': unknown image_model '{raw_model}'"
            )
            continue

        if allowed_models is not None and image_model not in allowed_models:
            continue

        queues[image_model].append(prompt)

    return dict(queues)


def refill_images(
    server_url: str,
    image_models: list[ImageModel] | None = None,
) -> None:
    """Fetch prompts missing images, group them into per-model queues,
    load one model at a time, generate & upload, then unload before the next model."""

    prompts = get_prompts_missing_images(server_url)

    logger.info(f"Got {len(prompts)} prompts in need of refill...")

    if len(prompts) == 0:
        logger.info("Nothing to do... exiting")
        return

    allowed = set(image_models) if image_models else None
    queues = _group_prompts_by_model(prompts, allowed_models=allowed)

    if not queues:
        logger.info("No matching prompts to refill after model filtering... exiting")
        return

    logger.info(
        "Built refill queues: " + ", ".join(f"{m.value}={len(ps)}" for m, ps in queues.items())
    )

    for image_model, model_prompts in queues.items():
        spec = get_model_spec(image_model)
        logger.info(f"Loading model '{image_model.value}' for {len(model_prompts)} prompt(s)...")
        pipe = spec.load()

        try:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                MofNCompleteColumn(),
                TimeElapsedColumn(),
                TimeRemainingColumn(),
                console=cli_utils.get_console(),
            ) as progress:
                task_id = progress.add_task(
                    f"Refilling [{image_model.value}]", total=len(model_prompts)
                )
                for prompt in model_prompts:
                    prompt_text = prompt["prompt"]
                    prompt_id = prompt["id"]
                    n_images = prompt["count_frames"] - prompt["count_images"]
                    display_model = WaveshareDisplay(prompt["display_model"])

                    if n_images <= 0:
                        progress.advance(task_id)
                        continue

                    width = display_model.width
                    height = display_model.height

                    logger.info(
                        f"[{image_model.value}] Generating {n_images} '{display_model}' "
                        f"image(s) for '{prompt_id[:10]}'..."
                    )

                    images = [
                        spec.generate(pipe, prompt_text, width=width, height=height)
                        for _ in range(n_images)
                    ]

                    upload_images(server_url, prompt_id, images)
                    progress.advance(task_id)
        finally:
            logger.info(f"Unloading model '{image_model.value}' from GPU...")
            unload_pipeline(pipe, spec.load)
