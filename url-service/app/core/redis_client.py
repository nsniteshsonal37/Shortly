import os
from dotenv import load_dotenv

load_dotenv()

try:
	import redis
except Exception:
	redis = None

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

_redis_client = None


def get_redis():
	"""Return a redis client. Returns None if redis package isn't available or connection fails."""
	global _redis_client
	if redis is None:
		return None

	if _redis_client is None:
		try:
			_redis_client = redis.from_url(REDIS_URL, decode_responses=True)
		except Exception:
			_redis_client = None

	return _redis_client


def get_cached_url(short_code: str) -> str | None:
	try:
		r = get_redis()
		if not r:
			return None
		return r.get(f"short:{short_code}")
	except Exception:
		return None


def set_cached_url(short_code: str, original_url: str, ex: int = 86400):
	try:
		r = get_redis()
		if not r:
			return
		r.set(f"short:{short_code}", original_url, ex=ex)
	except Exception:
		pass


def delete_cached_url(short_code: str):
	try:
		r = get_redis()
		if not r:
			return
		r.delete(f"short:{short_code}")
	except Exception:
		pass
