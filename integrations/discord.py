import json
import logging
import re
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5


def escape(text):
    return re.sub(r"([\\*_~`|>])", r"\\\1", str(text))


def send(webhook, content):
    payload = {"content": content, "allowed_mentions": {"parse": []}}

    request = urllib.request.Request(
        webhook,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "GenericCTF"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return 200 <= response.status < 300
    except urllib.error.HTTPError as error:
        logger.warning("Discord webhook rejected the message with HTTP %s", error.code)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        logger.warning("Discord webhook is unreachable: %s", type(error).__name__)
    return False
