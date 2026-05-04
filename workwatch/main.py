import logging, os, sys
LOG_FILE = os.path.join(os.path.dirname(__file__), "logs", "workwatch.log")
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
logging.basicConfig(level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s - %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"),
              logging.StreamHandler(sys.stdout)])
logger = logging.getLogger(__name__)
from database.db_manager import initialize_database
from auth.login import LoginWindow
from auth.register import RegisterWindow
from dashboard.dashboard import Dashboard

class WorkWatchApp:
    def __init__(self):
        initialize_database()
        self._show_login()
    def _show_login(self):
        LoginWindow(on_success=self._on_login_success,
                    on_register=self._show_register).run()
    def _show_register(self):
        RegisterWindow(on_success=lambda _uid: self._show_login()).run()
    def _on_login_success(self, user_info):
        Dashboard(user_info=user_info, on_logout=self._show_login).run()

if __name__ == "__main__":
    WorkWatchApp()