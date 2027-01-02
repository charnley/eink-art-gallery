import logging
from pathlib import Path

from desktop_server import cli_utils
from desktop_server.canvas_client import color_range_from_display, post_prompts
from desktop_server.generate_prompts import (
    DEFAULT_DRAFT_MODEL_PATH,
    DEFAULT_MODEL,
    DEFAULT_MODEL_PATH,
    LLAMA_BASE_URL,
    default_system_prompt_path,
    generate_prompts_for_themes,
    llama_session,
)
from shared_constants import DEFAULT_IMAGE_MODEL, ImageModel, WaveshareDisplay

logger = logging.getLogger(__name__)


def main(args=None):

    import argparse

    cli_utils.setup_logging()

    parser = argparse.ArgumentParser(
        description="Generate image prompts from a theme using a local LLM via llama.cpp."
    )
    parser.add_argument(
        "--theme", type=str, required=True, help="Theme or style string to generate prompts for"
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
        "--count", type=int, default=5, help="Number of prompts to generate (default: 5)"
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

    # Output options — at least one required
    parser.add_argument(
        "--canvas-server-url", type=str, help="Canvas coordinator URL to POST prompts to"
    )
    parser.add_argument(
        "--image-model",
        type=ImageModel,
        choices=list(ImageModel),
        help="Image model enum (required with --canvas-server-url)",
        default=DEFAULT_IMAGE_MODEL,
    )
    parser.add_argument(
        "--display-model",
        type=WaveshareDisplay,
        choices=list(WaveshareDisplay),
        help="Display model (required with --canvas-server-url)",
    )
    parser.add_argument(
        "--output-filename", type=Path, help="Optional local output .txt file for debugging"
    )

    args = parser.parse_args(args)

    assert (
        args.canvas_server_url or args.output_filename
    ), "At least one of --canvas-server-url or --output-filename must be provided"

    if args.canvas_server_url:
        assert args.display_model, "--display-model is required when using --canvas-server-url"
        assert args.image_model, "--image-model is required when using --canvas-server-url"

    system_prompt_path = args.system_prompt or default_system_prompt_path(args.image_model)
    assert system_prompt_path.is_file(), f"System prompt file not found: {system_prompt_path}"
    logger.info(f"Using system prompt: {system_prompt_path}")
    system_prompt = system_prompt_path.read_text()
    task_template = args.task_prompt.read_text()

    color_range = color_range_from_display(args.display_model) if args.display_model else "BW"

    logger.info(f"Theme: {args.theme}")
    logger.info(f"Display model: {args.display_model} -> color range: {color_range}")
    logger.info(f"Generating '{args.count}' prompts using '{args.model}'")

    with llama_session(
        model=args.model,
        model_path=args.model_path,
        draft_model_path=args.draft_model_path,
        base_url=args.llama_url,
    ):
        prompts = generate_prompts_for_themes(
            [args.theme],
            args.count,
            color_range=color_range,
            system_prompt=system_prompt,
            task_template=task_template,
            model=args.model,
            base_url=args.llama_url,
        )

    logger.info(f"Generated {len(prompts)} prompts total")

    if args.output_filename:
        args.output_filename.parent.mkdir(parents=True, exist_ok=True)
        args.output_filename.write_text("\n".join(prompts) + "\n")
        logger.info(f"Written to {args.output_filename}")

    if args.canvas_server_url:
        post_prompts(
            prompts,
            image_model=args.image_model,
            display_model=args.display_model,
            server_url=args.canvas_server_url,
        )


if __name__ == "__main__":
    main()
