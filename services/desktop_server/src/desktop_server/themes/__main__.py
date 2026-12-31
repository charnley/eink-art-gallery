import logging
from pathlib import Path

from desktop_server import cli_utils
from desktop_server.canvas_client import post_prompts
from pydantic import BaseModel
from shared_constants import ImageModel, WaveshareDisplay

logger = logging.getLogger(__name__)


class PromptInput(BaseModel):
    filename: Path
    image_model: ImageModel
    display_model: WaveshareDisplay


def refill_prompts(prompts: list[PromptInput], server_url: str):

    for prompt in prompts:

        with open(prompt.filename, "r") as f:
            lines = [line.strip() for line in f.readlines()]

        post_prompts(
            lines,
            image_model=prompt.image_model,
            display_model=prompt.display_model,
            server_url=server_url,
        )

        logger.info(f"Database enriched with {len(lines)} prompts")


def handlePromptInput(input):

    vars = input.split()

    assert len(vars) == 3

    filename = Path(vars[0])
    image_model = ImageModel(vars[1])
    display_model = WaveshareDisplay(vars[2])

    assert filename.is_file(), f"{filename} does not exist"

    return PromptInput(
        filename=filename,
        image_model=image_model,
        display_model=display_model,
    )


def main(args=None):

    import argparse

    cli_utils.setup_logging()
    cli_utils.ignore_user_warnings()

    parser = argparse.ArgumentParser()

    parser.add_argument("--canvas-server-url", type=str)
    parser.add_argument("--prompts", type=str, nargs="+")
    args = parser.parse_args(args)

    prompts = [handlePromptInput(x) for x in args.prompts]

    assert args.canvas_server_url, "Need a server url to fetch and push to"

    refill_prompts(prompts, args.canvas_server_url)


if __name__ == "__main__":
    main()
