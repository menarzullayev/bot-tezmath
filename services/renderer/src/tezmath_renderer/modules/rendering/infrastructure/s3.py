import asyncio
import logging
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from tezmath_renderer.shared import observability
from tezmath_renderer.shared.config import get_settings

logger = logging.getLogger(__name__)
STORE_TIMEOUT_S = 2.0  # a check that takes longer means the store is down
_warned_status: set[int] = set()


def upload_to_s3(data: bytes, filename: str) -> str:
    settings = get_settings()
    s3 = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
    )
    s3.put_object(
        Bucket=settings.s3_bucket,
        Key=f"renders/{filename}",
        Body=data,
        ContentType="image/png",
        ACL="public-read",
    )
    return f"{settings.public_url}/{settings.s3_bucket}/renders/{filename}"


@lru_cache(maxsize=1)
def _check_client() -> Any:
    """One client for the readiness check: short timeouts and no retries, so a stuck store cannot
    pile up threads (boto3 defaults wait 60 s and retry)."""
    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        config=Config(
            connect_timeout=STORE_TIMEOUT_S,
            read_timeout=STORE_TIMEOUT_S,
            retries={"max_attempts": 0},
        ),
    )


def _head_bucket() -> bool:
    """True when the store answers below 500: a 403 means the store is up and this key cannot read
    the bucket. A 5xx or no answer raises, which the caller reads as down."""
    try:
        _check_client().head_bucket(Bucket=get_settings().s3_bucket)
    except ClientError as error:
        status = int(error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))
        if status < 500:
            if status not in _warned_status:
                _warned_status.add(status)
                logger.warning("object store answered %s to the readiness check", status)
            return True
        raise
    return True


async def check_live() -> bool:
    """One object store answer per minute: records the result and returns it (2 s timeout).

    The renderer has no database; its only dependency is the store it writes renders to.
    """
    try:
        async with asyncio.timeout(STORE_TIMEOUT_S):
            up = await asyncio.to_thread(_head_bucket)
    except Exception:  # no answer, a 5xx or a timeout: not ready
        up = False
    if up:
        observability.mark_store_ok()
    else:
        observability.mark_store_down()
    return up
