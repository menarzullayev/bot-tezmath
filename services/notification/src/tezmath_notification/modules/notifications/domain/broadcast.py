"""Broadcast rules: queue name, batch size and the batching of recipients."""

BROADCAST_QUEUE = "notification.broadcast"
BATCH_SIZE = 25
DELAY_BETWEEN_BATCHES = 1.0  # seconds


def batches(user_ids: list[int], size: int) -> list[list[int]]:
    return [user_ids[i : i + size] for i in range(0, len(user_ids), size)]
