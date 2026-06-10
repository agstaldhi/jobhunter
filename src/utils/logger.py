import sys
import datetime
from loguru import logger

def setup_logger(level="INFO", log_file="logs/jobhunter.log", max_size_mb=10, retention=5):
    """Configures the loguru logger with console and file output."""
    logger.remove()  # Remove default handler
    
    # Add clean console handler
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level=level,
    )
    
    # Add file handler with rotation and retention
    if log_file is None:
        log_file = "logs/jobhunter.log"
        
    logger.add(
        log_file,
        rotation=f"{max_size_mb} MB",
        retention=retention,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level=level,
        encoding="utf-8",
        enqueue=True,
    )

# Initialize with standard defaults (writes to logs/jobhunter.log by default)
setup_logger()
