"""从 soc-sign-bitcoinotc.csv.gz 生成 TuGraph 导入所需的 CSV 文件。

输入列: src, dst, rating, time(unix 秒, 含小数)
输出:
  import/user.csv  : uid
  import/rates.csv : src, dst, rating, ts, datetime
"""
from __future__ import annotations

import csv
import gzip
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = [
    ROOT / "data" / "soc-sign-bitcoinotc.csv.gz",
    ROOT.parent / "soc-sign-bitcoinotc.csv.gz",
]
DOWNLOAD_URL = "https://snap.stanford.edu/data/soc-sign-bitcoinotc.csv.gz"
IMPORT = ROOT / "import"


def ensure_source() -> Path:
    """优先使用仓库内数据集，其次本地数据集，最后从 SNAP 下载。"""
    for path in CANDIDATES:
        if path.exists():
            return path
    target = CANDIDATES[0]
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {DOWNLOAD_URL}")
    urllib.request.urlretrieve(DOWNLOAD_URL, target)
    return target


def main() -> None:
    IMPORT.mkdir(parents=True, exist_ok=True)
    source = ensure_source()
    users: set[int] = set()
    edges: list[tuple[int, int, int, float]] = []

    with gzip.open(source, "rt", encoding="utf-8") as fh:
        for raw in fh:
            parts = raw.strip().split(",")
            if len(parts) != 4:
                continue
            src, dst = int(parts[0]), int(parts[1])
            rating, ts = int(parts[2]), float(parts[3])
            users.add(src)
            users.add(dst)
            edges.append((src, dst, rating, ts))

    with (IMPORT / "user.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["uid"])
        writer.writerows((uid,) for uid in sorted(users))

    with (IMPORT / "rates.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["src", "dst", "rating", "ts", "datetime"])
        for src, dst, rating, ts in edges:
            dt = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow([src, dst, rating, f"{ts:.5f}", dt])

    print(f"users={len(users)} edges={len(edges)}")


if __name__ == "__main__":
    main()
