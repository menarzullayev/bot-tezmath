import boto3

from tezmath_renderer.shared.config import get_settings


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
