"""Cho phép `import agent...` khi chạy pytest từ thư mục gốc dự án."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
