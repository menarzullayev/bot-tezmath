import os
import sys

from hypothesis import HealthCheck
from hypothesis import settings as hypothesis_settings

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../src"))


hypothesis_settings.register_profile(
    "ci",
    max_examples=50,
    deadline=None,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
hypothesis_settings.load_profile("ci")
