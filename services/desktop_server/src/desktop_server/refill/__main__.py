import argparse
from datetime import timedelta
from pathlib import Path

from desktop_server import cli_utils
from desktop_server.generate_prompts import (
    DEFAULT_DRAFT_MODEL_PATH,
    DEFAULT_MODEL,
    DEFAULT_MODEL_PATH,
    LLAMA_BASE_URL,
    default_system_prompt_path,
)
from desktop_server.refill.images import refill_images
from desktop_server.refill.prompts import refill_prompts
from desktop_server.refill.time_utils import parse_time_period
from shared_constants import DEFAULT_IMAGE_MODEL, ImageModel


def _add_prompts_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--theme", type=str, required=True, help="Theme or style string to generate prompts for"
    )
    count_time_group = parser.add_mutually_exclusive_group()
    count_time_group.add_argument(
        "--count",
        type=int,
        default=None,
        help="Number of prompts to generate per display model (default: 5, unless --time is given)",
    )
    count_time_group.add_argument(
        "--time",
        type=str,
        default=None,
        help="Time period to cover, e.g. '1 week', '3 days', '2 hours'",
    )
    parser.add_argument(
        "--system-prompt",
        type=Path,
        default=None,
        help="System prompt file (defaults to assets/prompt_system_<model>.txt for --image-model)",
    )
    parser.add_argument(
        "--task-prompt",
        type=Path,
        required=True,
        help="Task prompt template file (e.g. assets/prompt_task.txt)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=DEFAULT_MODEL,
        help=f"llama.cpp model ID to use (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--model-path",
        type=Path,
        default=DEFAULT_MODEL_PATH,
        help=f"Path to GGUF model file (default: {DEFAULT_MODEL_PATH})",
    )
    parser.add_argument(
        "--draft-model-path",
        type=Path,
        default=DEFAULT_DRAFT_MODEL_PATH,
        help=f"Path to optional MTP draft GGUF model file (default: {DEFAULT_DRAFT_MODEL_PATH})",
    )
    parser.add_argument(
        "--llama-url",
        type=str,
        default=LLAMA_BASE_URL,
        help=f"llama.cpp server base URL (default: {LLAMA_BASE_URL})",
    )
    parser.add_argument(
        "--image-model",
        type=ImageModel,
        choices=list(ImageModel),
        default=DEFAULT_IMAGE_MODEL,
        help=f"Image generation model enum to tag prompts with (default: {DEFAULT_IMAGE_MODEL.value})",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Refill the canvas coordinator: generate prompts from a theme via llama.cpp, "
            "generate images for prompts missing them."
        )
    )
    parser.add_argument(
        "--server-url",
        type=str,
        required=True,
        help="Canvas coordinator URL (fetch frames/prompts, post prompts/images)",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    prompts_parser = subparsers.add_parser(
        "prompts", help="Generate prompts from a theme and post them"
    )
    _add_prompts_arguments(prompts_parser)

    images_parser = subparsers.add_parser(
        "images", help="Generate images for prompts missing them"
    )
    images_parser.add_argument(
        "--image-model",
        type=ImageModel,
        choices=list(ImageModel),
        nargs="+",
        default=None,
        help="Optional filter: only refill prompts for the given image model(s)",
    )

    all_parser = subparsers.add_parser(
        "all", help="Refill prompts first, then generate missing images"
    )
    _add_prompts_arguments(all_parser)

    return parser


def main(args=None):
    cli_utils.setup_logging()
    cli_utils.ignore_user_warnings()

    parser = build_parser()
    args = parser.parse_args(args)

    if args.command in ("prompts", "all"):
        system_prompt_path = args.system_prompt or default_system_prompt_path(args.image_model)
        assert system_prompt_path.is_file(), f"System prompt file not found: {system_prompt_path}"
        assert args.task_prompt.is_file(), f"Task prompt file not found: {args.task_prompt}"

        count: int | None = args.count
        time_period: timedelta | None = None

        if args.time:
            time_period = parse_time_period(args.time)
        elif count is None:
            count = 5

        refill_prompts(
            theme=args.theme,
            count=count,
            canvas_server_url=args.server_url,
            system_prompt=system_prompt_path.read_text(),
            task_template=args.task_prompt.read_text(),
            model=args.model,
            image_model=args.image_model,
            time_period=time_period,
            model_path=args.model_path,
            draft_model_path=args.draft_model_path,
            llama_url=args.llama_url,
        )

    if args.command == "images":
        refill_images(args.server_url, image_models=args.image_model)
    elif args.command == "all":
        refill_images(args.server_url)


if __name__ == "__main__":
    main()
