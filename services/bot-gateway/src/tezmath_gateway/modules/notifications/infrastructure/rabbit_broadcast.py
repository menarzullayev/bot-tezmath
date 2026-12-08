class UnwiredBroadcaster:
    """Broadcast is registered nowhere (admin handlers are not wired), so publishing is refused.

    The old code imported a `_get_channel` that never existed in queue_producer and an
    aio_pika package that is not in the locked dependencies. Kept as an explicit refusal.
    """

    async def publish(self, message: str) -> str:
        raise NotImplementedError("broadcast publishing is not wired in bot-gateway")
