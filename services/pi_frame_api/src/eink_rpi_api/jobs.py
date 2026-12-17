import logging

from . import displaying

logger = logging.getLogger(__name__)


def clear():
    logger.info("Nightly reset")
    with displaying.session():
        displaying.init()
        displaying.clear()
        displaying.sleep()
