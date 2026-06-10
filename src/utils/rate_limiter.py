import asyncio
import random
from src.utils.logger import logger

class RateLimiter:
    def __init__(self, min_delay=2, max_delay=5):
        self.min_delay = min_delay
        self.max_delay = max_delay

    async def delay(self):
        """Asynchronously sleeps for a random amount of time between min_delay and max_delay."""
        sleep_time = random.uniform(self.min_delay, self.max_delay)
        logger.debug(f"RateLimiter: Sleeping for {sleep_time:.2f} seconds")
        await asyncio.sleep(sleep_time)

    def delay_sync(self):
        """Synchronously sleeps for a random amount of time between min_delay and max_delay."""
        import time
        sleep_time = random.uniform(self.min_delay, self.max_delay)
        logger.debug(f"RateLimiter (sync): Sleeping for {sleep_time:.2f} seconds")
        time.sleep(sleep_time)
