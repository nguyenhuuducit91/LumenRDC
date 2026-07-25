#!/usr/bin/env python3
"""Chạy toàn bộ test và ẩn cảnh báo không thuộc dự án.

    python3 run_tests.py            # chạy tất cả
    python3 run_tests.py -v         # chi tiết hơn

PyGObject của hệ thống (``gi/events.py``) vẫn gọi vài API asyncio bị đánh dấu
sẽ gỡ ở Python 3.16, nên Python phun DeprecationWarning mỗi lần dùng gi. Đó là
cảnh báo của thư viện hệ thống, không phải code của ta. Ta lọc chúng ở đây và
dùng ``TextTestRunner`` mặc định (``warnings=None``) — khác với
``python -m unittest`` vốn ép lại bộ lọc về ``default`` và làm hiện lại cảnh báo.
"""

import sys
import unittest
import warnings


def main() -> int:
    warnings.filterwarnings("ignore", category=DeprecationWarning, module=r"gi\..*")

    verbosity = 2 if "-v" in sys.argv else 1
    suite = unittest.TestLoader().discover("tests", top_level_dir=".")
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
