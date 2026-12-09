import os
import sys
import tempfile

from hypothesis import HealthCheck
from hypothesis import settings as hypothesis_settings

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(tempfile.gettempdir(), "notification-test.db").replace("\\", "/"),
)
os.environ.setdefault("BOT_TOKEN", "123456:fake-token")
os.environ.setdefault("HEALTH_PORT", "0")


hypothesis_settings.register_profile(
    "ci",
    max_examples=50,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
hypothesis_settings.load_profile("ci")
