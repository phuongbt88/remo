#!/usr/bin/env python3
"""
Structured Logging Configuration for Social Listening Backend
Provides production-ready logging with rotation, timestamps, and log levels.
"""

import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from datetime import datetime


# Log directory configuration
LOG_DIR = Path('/var/log/social-listening')
LOG_DIR.mkdir(parents=True, exist_ok=True)

# Log file paths
APP_LOG = LOG_DIR / 'app.log'
ERROR_LOG = LOG_DIR / 'errors.log'

# Log format with timestamp, level, module, and message
LOG_FORMAT = '%(asctime)s - %(levelname)s - [%(name)s] - %(message)s'
DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# Alternative JSON format for structured logging
JSON_FORMAT = '{"timestamp": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}'


class SocialListeningFormatter(logging.Formatter):
    """
    Custom formatter for Social Listening logs with color support for console.
    """
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
    }
    RESET = '\033[0m'
    
    def __init__(self, fmt=None, datefmt=None, use_colors=True):
        super().__init__(fmt, datefmt)
        self.use_colors = use_colors
    
    def format(self, record):
        """Format the log record with optional colors."""
        # Add timestamp in ISO format
        record.iso_timestamp = datetime.now().isoformat()
        
        # Format the message
        formatted = super().format(record)
        
        # Add colors for console output
        if self.use_colors and sys.stderr.isatty():
            color = self.COLORS.get(record.levelname, '')
            if color:
                formatted = f"{color}{formatted}{self.RESET}"
        
        return formatted


class ContextFilter(logging.Filter):
    """
    Filter that adds context information to log records.
    """
    
    def __init__(self, service_name='social-listening'):
        super().__init__()
        self.service_name = service_name
    
    def filter(self, record):
        """Add service context to record."""
        record.service = self.service_name
        record.hostname = self._get_hostname()
        return True
    
    def _get_hostname(self):
        """Get hostname for logging context."""
        try:
            import socket
            return socket.gethostname()
        except:
            return 'unknown'


def setup_logging(level=logging.INFO, log_dir=None, use_colors=True):
    """
    Configure logging for Social Listening backend.
    
    Args:
        level: Logging level (default: INFO)
        log_dir: Custom log directory (default: /var/log/social-listening)
        use_colors: Use colored output for console (default: True)
    
    Returns:
        logging.Logger: Configured logger instance
    """
    global LOG_DIR, APP_LOG, ERROR_LOG
    
    # Use custom log directory if provided
    if log_dir:
        LOG_DIR = Path(log_dir)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        APP_LOG = LOG_DIR / 'app.log'
        ERROR_LOG = LOG_DIR / 'errors.log'
    
    # Create formatters
    standard_formatter = SocialListeningFormatter(LOG_FORMAT, DATE_FORMAT, use_colors)
    
    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(standard_formatter)
    root_logger.addHandler(console_handler)
    
    # File handler for all logs (with rotation)
    file_handler = RotatingFileHandler(
        APP_LOG,
        maxBytes=10*1024*1024,  # 10 MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(standard_formatter)
    root_logger.addHandler(file_handler)
    
    # Error-only file handler
    error_handler = RotatingFileHandler(
        ERROR_LOG,
        maxBytes=5*1024*1024,  # 5 MB
        backupCount=3,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(standard_formatter)
    root_logger.addHandler(error_handler)
    
    # Set specific logger levels
    logging.getLogger('werkzeug').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    
    return root_logger


def get_logger(name, level=None):
    """
    Get a configured logger with the given name.
    
    Args:
        name: Logger name (usually __name__)
        level: Optional logging level
    
    Returns:
        logging.Logger: Configured logger instance
    """
    logger = logging.getLogger(name)
    if level:
        logger.setLevel(level)
    return logger


def log_request(logger, request, additional_info=None):
    """
    Log an HTTP request with structured information.
    
    Args:
        logger: Logger instance
        request: Flask request object
        additional_info: Optional dict of additional info to log
    """
    info = {
        'method': request.method,
        'path': request.path,
        'remote_addr': request.remote_addr,
        'user_agent': request.user_agent.string if request.user_agent else None,
    }
    if additional_info:
        info.update(additional_info)
    
    logger.info(f"API Request: {info}")


def log_response(logger, response, duration_ms=None):
    """
    Log an HTTP response with structured information.
    
    Args:
        logger: Logger instance
        response: Flask response object
        duration_ms: Optional request duration in milliseconds
    """
    info = {
        'status_code': response.status_code,
    }
    if duration_ms:
        info['duration_ms'] = duration_ms
    
    if response.status_code >= 400:
        logger.warning(f"API Response: {info}")
    else:
        logger.debug(f"API Response: {info}")


def log_error(logger, error, context=None):
    """
    Log an error with context information.
    
    Args:
        logger: Logger instance
        error: Exception or error message
        context: Optional dict of context information
    """
    import traceback
    
    error_info = {
        'error': str(error),
        'type': type(error).__name__,
    }
    if context:
        error_info['context'] = context
    
    # Get stack trace
    error_info['traceback'] = traceback.format_exc()
    
    logger.error(f"Error: {error_info}")


# Initialize logging on module import
def init_app_logging(app_name='social-listening', level=logging.INFO):
    """
    Initialize logging for the application.
    
    Call this at the start of your Flask app.
    
    Args:
        app_name: Application name for context
        level: Logging level
    
    Returns:
        logging.Logger: Application logger
    """
    setup_logging(level=level)
    logger = get_logger(app_name)
    logger.info(f"Logging initialized - Level: {logging.getLevelName(level)}")
    logger.info(f"Log directory: {LOG_DIR}")
    return logger


# Convenience function for creating module loggers
def create_module_logger(module_name):
    """
    Create a logger for a specific module.
    
    Args:
        module_name: Module name (usually __name__)
    
    Returns:
        logging.Logger: Module logger
    """
    return get_logger(module_name)


if __name__ == '__main__':
    # Test logging setup
    logger = init_app_logging()
    
    logger.debug("This is a debug message")
    logger.info("This is an info message")
    logger.warning("This is a warning message")
    logger.error("This is an error message")
    logger.critical("This is a critical message")
    
    print(f"\nLogs written to: {LOG_DIR}")
    print(f"App log: {APP_LOG}")
    print(f"Error log: {ERROR_LOG}")