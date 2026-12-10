import asyncio

import boto3

from tezmath_renderer.shared import observability
from tezmath_renderer.shared.config import get_settings

STORE_TIMEOUT_S = 2.0  # the object store is not ready when a check takes longer than this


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


def _head_bucket() -> None:
    settings = get_settings()
    s3 = boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
    )
    s3.head_bucket(Bucket=settings.s3_bucket)


async def check_live() -> bool:
    """One object store round trip per minute: records the result and returns it (2 s timeout).

    The renderer has no database; its only dependency is the bucket it writes renders to.
    """
    try:
        async with asyncio.timeout(STORE_TIMEOUT_S):
            await asyncio.to_thread(_head_bucket)
    except Exception:  # any failure, a timeout included, means not ready
        observability.mark_store_down()
        return False
    observability.mark_store_ok()
    return True
