import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))

os.environ.setdefault("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
os.environ.setdefault("DATABASE_URL", "postgresql://ci:ci@127.0.0.1:15470/ci_notification")
os.environ.setdefault("BOT_TOKEN", "123456:fake-token")
os.environ.setdefault("HEALTH_PORT", "0")
