import os
import yaml
from src.utils.logger import logger, setup_logger

def load_config(config_path="config/config.yaml") -> dict:
    """Loads and validates the configuration YAML file."""
    if not os.path.exists(config_path):
        logger.error(f"Configuration file not found at: {config_path}")
        raise FileNotFoundError(f"Configuration file not found at: {config_path}")
    
    with open(config_path, 'r', encoding='utf-8') as f:
        try:
            config = yaml.safe_load(f)
        except yaml.YAMLError as e:
            logger.error(f"Error parsing config.yaml: {e}")
            raise e
            
    validate_config(config)
    
    # Re-initialize logger with settings from configuration
    logging_config = config.get('logging', {})
    setup_logger(
        level=logging_config.get('level', 'INFO'),
        log_file=logging_config.get('log_file', 'logs/jobhunter.log'),
        max_size_mb=logging_config.get('max_file_size_mb', 10)
    )
    
    return config

def validate_config(config: dict):
    """Validates that all necessary sections and keys are present in the config."""
    required_keys = ['profile', 'search', 'llm', 'google_sheets', 'deduplication', 'output']
    for key in required_keys:
        if key not in config:
            raise KeyError(f"Missing required configuration section: '{key}'")
            
    # Validate profile
    profile = config['profile']
    for field in ['name', 'email', 'phone', 'cv_s1_path', 'cv_sma_path']:
        if field not in profile or not profile[field]:
            raise KeyError(f"Missing or empty profile field: '{field}' in config.yaml")
            
    # Validate google_sheets
    sheets = config['google_sheets']
    for field in ['credentials_path', 'spreadsheet_id']:
        if field not in sheets or not sheets[field]:
            raise KeyError(f"Missing or empty google_sheets field: '{field}' in config.yaml")
            
    # Validate LLM
    llm = config['llm']
    for field in ['base_url', 'model_fast', 'model_quality']:
        if field not in llm or not llm[field]:
            raise KeyError(f"Missing or empty llm field: '{field}' in config.yaml")

def load_cv(cv_path: str) -> str:
    """Reads the Markdown CV file and returns its content as a string."""
    if not os.path.exists(cv_path):
        logger.error(f"CV file not found at: {cv_path}")
        raise FileNotFoundError(f"CV file not found at: {cv_path}")
    with open(cv_path, 'r', encoding='utf-8') as f:
        return f.read()
