import redis
import os
from fastapi import HTTPException, Request

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
r = redis.from_url(REDIS_URL, decode_responses=True)

LIMIT = 100
WINDOW = 600 # 10 minutes in seconds

async def rate_limiter(request: Request):
    client_ip = request.client.host
    key = f"rate_limit:{client_ip}"
    
    current = r.get(key)
    
    if current and int(current) >= LIMIT:
        raise HTTPException(status_code=429, detail="Too Many Requests")
    
    pipe = r.pipeline()
    pipe.incr(key)
    if not current:
        pipe.expire(key, WINDOW)
    pipe.execute()
