import uvicorn
from .logging_config import LOGGING_CONFIG

import logging
logging.getLogger().info("Logging system initialized")

uvicorn.run(
    "app.main:app",
    host="0.0.0.0",
    port=8000,
    log_config=LOGGING_CONFIG,
    proxy_headers=True,
    forwarded_allow_ips="*",
)