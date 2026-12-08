import logging

import aiohttp

logger = logging.getLogger(__name__)


async def send_message(api_base: str, bot_token: str, telegram_id: int, text: str) -> bool:
    timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=10)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=True) as client:
        try:
            async with client.post(
                f"{api_base}/sendMessage",
                json={"chat_id": telegram_id, "text": text, "parse_mode": "Markdown"},
                allow_redirects=False,
            ) as r:
                return r.status == 200
        except Exception as e:
            # some aiohttp errors print the request URL, which holds the bot token
            logger.warning(f"Send failed for {telegram_id}: {str(e).replace(bot_token, '***')}")
            return False
