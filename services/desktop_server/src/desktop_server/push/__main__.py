import logging

from desktop_server import cli_utils, network_utils
from desktop_server.art_generator import (
    get_model_spec,
    load_flux_schnell,
    prompt_flux_schnell,
    unload_pipeline,
)
from shared_constants import DEFAULT_IMAGE_MODEL, ImageModel
from shared_image_utils.dithering import atkinson_dither, image_split_red_channel

logger = logging.getLogger(__name__)


def push_picture(args):

    # Generate random prompt first
    if args.prompt is None:
        logger.info("Generating a random prompt")
        prompt = "ink drawing, man yelling, with sign saying 'prompt not found'"

    else:
        prompt = " ".join(args.prompt)

    logger.info(f"prompt: {prompt}")
    logger.info("Generating a random photo")

    load_func = None
    prompt_func = None

    if args.use_red:
        logger.info("Add some red")
        prompt = prompt.replace("bw", "bw and red")

    if args.method == "FluxSchnell":
        load_func = load_flux_schnell
        prompt_func = prompt_flux_schnell
    else:
        spec = get_model_spec(ImageModel(args.method))
        load_func = spec.load
        prompt_func = spec.generate

    assert load_func is not None
    assert prompt_func is not None

    # okay
    pipe = load_func()
    image = prompt_func(pipe, prompt)

    # Free GPU Mem
    unload_pipeline(pipe, load_func)

    # Dither

    if args.use_red:
        logger.info("splitting and dithering the picture")
        image_r, image_b = image_split_red_channel(image)
        image_r = atkinson_dither(image_r)
        image_b = atkinson_dither(image_b)
        logger.info("Sending it to red paper frame")
        r = network_utils.send_photo_red(image_b, image_r, f"{args.url}/display/redImage")

    else:
        logger.info("dithering the picture")
        logger.info("Sending it to paper frame")
        image = atkinson_dither(image)
        r = network_utils.send_photo(image, f"{args.url}/display/image")

    logger.info(f"Got {r} after {r.elapsed.total_seconds()} seconds")


def main(args=None):

    import argparse

    cli_utils.setup_logging()
    cli_utils.ignore_user_warnings()

    parser = argparse.ArgumentParser()

    parser.add_argument("--prompt", type=str, default=None, nargs="+")
    parser.add_argument(
        "--method",
        type=str,
        default=DEFAULT_IMAGE_MODEL.value,
        choices=[m.value for m in ImageModel] + ["SD3", "FluxSchnell"],
    )
    parser.add_argument("--use-red", action="store_true", default=False)
    parser.add_argument("--url", type=str)

    args = parser.parse_args(args)

    assert args.url is not None

    push_picture(args)


if __name__ == "__main__":
    main()
