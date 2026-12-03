import logging
import re


class RedactPublicToken(logging.Filter):
    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(re.sub(r"(/(?:api/venture-v2/public/order-forms|venture-order)/)[^/?\s]+", r"\1[redacted]", value)
                                if isinstance(value, str) else value for value in record.args)
        return True


def install_token_filter():
    logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactPublicToken) for f in logger.filters):
        logger.addFilter(RedactPublicToken())
