import asyncio
from functools import wraps


def async_retry(max_attempts: int = 3, delay: float = 0.5):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_err = None
            for attempt in range(max_attempts):
                try:
                    return await func(*args, **kwargs)
                except Exception as exc:
                    last_err = exc
                    await asyncio.sleep(delay * (2 ** attempt))
            raise last_err

        return wrapper

    return decorator
