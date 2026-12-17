#!/usr/bin/env python3
"""逐源验证：仅对 mode=http 的源发一次 GET，报告可达性。不修改状态。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fetch  # noqa: E402


def main():
    print("key | mode | 结果")
    for key, s in fetch.SOURCES.items():
        if s["mode"] != "http":
            print(f"{key} | {s['mode']} | 跳过")
            continue
        try:
            fetch.http_get(s["url"], timeout=15, retries=0)
            print(f"{key} | http | OK")
        except Exception as e:  # noqa: BLE001
            print(f"{key} | http | 失败: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
