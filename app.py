"""
app.py — Entry point.

Run:
    streamlit run app.py
"""

from utils.logger import configure_logging
from config.settings import settings

# Configure logging BEFORE any other import that calls get_logger()
configure_logging(log_level=settings.log_level, log_dir=settings.log_dir)

from ui.chat_ui import run_app  # noqa: E402

if __name__ == "__main__" or True:
    run_app()
