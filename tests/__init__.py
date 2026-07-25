"""Bộ test tự động.

Chạy từ thư mục gốc của dự án:

    python3 -m unittest discover -s tests -t .

Phần kiểm chứng cần một máy Windows thật (đăng nhập NLA, clipboard hai chiều,
âm thanh, nhiều màn hình…) nằm ngoài phạm vi các test này — xem docs/plan.md.

Chạy bằng ``python3 run_tests.py`` để tự ẩn các DeprecationWarning của
PyGObject hệ thống; ``python3 -m unittest`` vẫn dùng được nhưng sẽ in kèm
các cảnh báo đó.
"""
