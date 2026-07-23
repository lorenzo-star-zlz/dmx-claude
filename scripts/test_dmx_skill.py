#!/usr/bin/env python3
"""Unit tests for the deterministic DMX skill controller."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import dmx_skill


ASSETS = dmx_skill.SKILL_DIR / "assets" / "manual-test-case"


class DMXSkillTest(unittest.TestCase):
    def test_bundle(self) -> None:
        result = dmx_skill.verify_bundle()
        self.assertEqual(result["tools"], 64)
        self.assertEqual(result["schemas"], 5)
        self.assertEqual(result["model_or_endpoint_config"], 0)

    def test_plot_request_matches_bundled_tool(self) -> None:
        result = dmx_skill.search_tools(
            "绘制 pressure_by_z.csv 中 Pressure 随 z 的变化曲线，最后 100 个点计算平均值"
        )
        self.assertEqual(result["matches"][0]["tool_id"], "lmh_general_plot_csv")

    def test_review_never_executes(self) -> None:
        params = json.loads((ASSETS / "plot.params.json").read_text(encoding="utf-8"))
        result = dmx_skill.review_tool("lmh_general_plot_csv", params)
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["requires_approval"])
        self.assertFalse(result["executed"])

    def test_plot_executes_without_changing_source(self) -> None:
        params = json.loads((ASSETS / "plot.params.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "pressure_by_z.csv"
            shutil.copy2(ASSETS / "pressure_by_z.csv", source)
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            previous = Path.cwd()
            try:
                import os

                os.chdir(root)
                result = dmx_skill.execute_tool(
                    "lmh_general_plot_csv", params, approved=True, allow_danger=False
                )
            finally:
                os.chdir(previous)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), before)
            output = root / "Pressure_avg100.png"
            self.assertTrue(output.is_file())
            self.assertEqual(output.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
            payload = json.loads(result["stdout"])
            self.assertAlmostEqual(
                payload["results"][0]["average"], 3329.31609616, places=8
            )

    def test_json_plan_and_apply(self) -> None:
        operations = json.loads(
            (ASSETS / "config.operations.json").read_text(encoding="utf-8")
        )
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "simulation.json"
            shutil.copy2(ASSETS / "simulation.working.json", target)
            plan = dmx_skill.plan_json(target, operations, None)
            self.assertEqual(plan["status"], "ready")
            self.assertEqual(plan["diff"][0]["before"], 0.4)
            result = dmx_skill.apply_json(
                target,
                operations,
                expected_digest=plan["source_digest"],
                output=None,
                approved=True,
            )
            self.assertEqual(result["status"], "completed")
            self.assertTrue(Path(result["backup"]).is_file())
            changed = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(changed["config"]["time_step_coeff"], 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
