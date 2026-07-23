#!/usr/bin/env python3
"""Draw numeric CSV series as PNG using only the Python standard library."""

from __future__ import annotations

import argparse
import binascii
import csv
import json
import math
import struct
import zlib
from pathlib import Path


WIDTH, HEIGHT = 1000, 600
LEFT, RIGHT, TOP, BOTTOM = 70, 30, 35, 65


def _chunk(kind: bytes, data: bytes) -> bytes:
    checksum = binascii.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def _save_png(path: Path, pixels: bytearray) -> None:
    rows = b"".join(
        b"\x00" + pixels[y * WIDTH * 3 : (y + 1) * WIDTH * 3]
        for y in range(HEIGHT)
    )
    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    payload = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(payload)


def _pixel(
    pixels: bytearray, x: int, y: int, color: tuple[int, int, int]
) -> None:
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        index = (y * WIDTH + x) * 3
        pixels[index : index + 3] = bytes(color)


def _line(
    pixels: bytearray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
    dx, sx = abs(x1 - x0), 1 if x0 < x1 else -1
    dy, sy = -abs(y1 - y0), 1 if y0 < y1 else -1
    error = dx + dy
    while True:
        _pixel(pixels, x0, y0, color)
        if x0 == x1 and y0 == y1:
            break
        twice = 2 * error
        if twice >= dy:
            error += dy
            x0 += sx
        if twice <= dx:
            error += dx
            y0 += sy


def _scale(value: float, minimum: float, maximum: float, start: int, end: int) -> int:
    if maximum == minimum:
        return (start + end) // 2
    return round(start + (value - minimum) * (end - start) / (maximum - minimum))


def draw_plot(
    x_values: list[float],
    y_values: list[float],
    average: float,
    output: Path,
) -> None:
    pixels = bytearray([255]) * (WIDTH * HEIGHT * 3)
    x_min, x_max = min(x_values), max(x_values)
    y_min, y_max = min(y_values + [average]), max(y_values + [average])
    if math.isclose(y_min, y_max):
        y_min -= 1
        y_max += 1
    x0, x1 = LEFT, WIDTH - RIGHT
    y0, y1 = HEIGHT - BOTTOM, TOP
    _line(pixels, x0, y0, x1, y0, (0, 0, 0))
    _line(pixels, x0, y0, x0, y1, (0, 0, 0))
    points = [
        (_scale(x, x_min, x_max, x0, x1), _scale(y, y_min, y_max, y0, y1))
        for x, y in zip(x_values, y_values)
    ]
    for first, second in zip(points, points[1:]):
        _line(pixels, first[0], first[1], second[0], second[1], (30, 90, 210))
    average_y = _scale(average, y_min, y_max, y0, y1)
    for start in range(x0, x1, 14):
        _line(
            pixels,
            start,
            average_y,
            min(start + 8, x1),
            average_y,
            (210, 40, 40),
        )
    _save_png(output, pixels)


def read_numeric_csv(path: Path) -> tuple[list[str], list[dict[str, float]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit("CSV 缺少表头")
        rows: list[dict[str, float]] = []
        for row in reader:
            numeric: dict[str, float] = {}
            for name, value in row.items():
                try:
                    numeric[str(name)] = float(str(value).strip())
                except ValueError:
                    continue
            if numeric:
                rows.append(numeric)
        if not rows:
            raise SystemExit("CSV 中没有数值数据")
        return [str(name) for name in reader.fieldnames], rows


def main() -> int:
    parser = argparse.ArgumentParser(description="绘制单个 CSV 的数值列")
    parser.add_argument("csv_file")
    parser.add_argument("-c", "--columns", nargs="+")
    parser.add_argument("-x", "--xaxis")
    parser.add_argument("-a", "--all", action="store_true")
    parser.add_argument("-w", "--window", type=int, default=50)
    args = parser.parse_args()
    if args.window <= 0:
        parser.error("window 必须大于 0")
    source = Path(args.csv_file).expanduser().resolve()
    if not source.is_file():
        parser.error(f"CSV 不存在：{source}")
    fieldnames, rows = read_numeric_csv(source)
    available = {
        name for name in fieldnames if any(name in numeric_row for numeric_row in rows)
    }
    if args.xaxis and args.xaxis not in available:
        parser.error(f"X 轴列不存在：{args.xaxis}")
    if args.all:
        columns = sorted(available - ({args.xaxis} if args.xaxis else set()))
    else:
        columns = args.columns or []
    if not columns:
        parser.error("请使用 -c 指定列或使用 -a")
    missing = [name for name in columns if name not in available]
    if missing:
        parser.error("列不存在：" + "、".join(missing))

    results = []
    for column in columns:
        pairs = []
        for index, row in enumerate(rows):
            if column in row and (not args.xaxis or args.xaxis in row):
                pairs.append(
                    (
                        row[args.xaxis] if args.xaxis else float(index),
                        row[column],
                    )
                )
        if not pairs:
            continue
        window = min(args.window, len(pairs))
        average = sum(value for _, value in pairs[-window:]) / window
        suffix = f"avg{window}" if window == args.window else "avg_all"
        output = Path.cwd() / f"{column}_{suffix}.png"
        draw_plot(
            [item[0] for item in pairs],
            [item[1] for item in pairs],
            average,
            output,
        )
        results.append(
            {
                "column": column,
                "xaxis": args.xaxis or "index",
                "rows": len(pairs),
                "window": window,
                "average": average,
                "output": str(output),
            }
        )
    print(
        json.dumps(
            {"source": str(source), "results": results},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
