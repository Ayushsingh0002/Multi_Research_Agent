import logging
import os
from datetime import datetime

def setup_logger(name):
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        if os.getenv("PUBLIC_DEMO") != "1":
            os.makedirs("backend/logs", exist_ok=True)
            file_handler = logging.FileHandler(f"backend/logs/research_{datetime.now():%Y%m%d}.log")
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
    return logger

logger = setup_logger("ResearchAgent")
