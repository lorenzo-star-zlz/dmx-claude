#!/usr/bin/env python3
"""Verify the deterministic DMX skill payload."""

import json

from dmx_skill import verify_bundle


def main() -> int:
    print(json.dumps(verify_bundle(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
