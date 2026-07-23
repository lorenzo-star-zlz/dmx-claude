#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""
Batch extract volume skin for turbo machine boundaries
Processing logic:
    1. Loop over each row (supports 1,2-4,5)
    2. For EACH boundary file of that row:
        - generate one JSON
        - run MeshTool once
        - rename output once
This ensures one BC per run.
"""

import os
import re
import json
import subprocess
import argparse
from pathlib import Path
import vtk

# ========================== USER CONFIGURABLE PATHS ==========================
MESH_TOOL_PATH    = "/nfs1/vv_MeshTool/install/MeshTool"
JSON_FILE_NAME    = "extract_volume_skin.json"
LD_LIBRARY_PATH   = "/nfs1/vv_MeshTool/install"
TOLERANCE         = 4.0e-6
AREA_CHANGE_THRESHOLD_PERCENT = 1.0  # 面积变化超过这个百分比就报警（%）
# ============================================================================

def read_vtk_points_cells(vtu_file):
    """Read NumberOfPoints and NumberOfCells from VTU header"""
    try:
        with open(vtu_file, "r", encoding="utf-8", errors="ignore") as f:
            header = f.read(8192)
        points = int(re.search(r'NumberOfPoints="(\d+)"', header).group(1))
        cells = int(re.search(r'NumberOfCells="(\d+)"', header).group(1))
        return points, cells
    except:
        return 0, 0

def compute_surface_area(vtu_file):
    """Compute surface area for UnstructuredGrid (supports quad & triangle)"""
    try:
        reader = vtk.vtkXMLUnstructuredGridReader()
        reader.SetFileName(str(vtu_file))
        reader.Update()
        grid = reader.GetOutput()

        geom = vtk.vtkGeometryFilter()
        geom.SetInputData(grid)
        geom.Update()

        tri = vtk.vtkTriangleFilter()
        tri.SetInputData(geom.GetOutput())
        tri.PassLinesOff()
        tri.PassVertsOff()
        tri.Update()

        mass = vtk.vtkMassProperties()
        mass.SetInputConnection(tri.GetOutputPort())
        mass.Update()
        return mass.GetSurfaceArea()
    except:
        return 0.0

def parse_row_numbers(row_str):
    rows = []
    parts = row_str.strip().split(",")
    for part in parts:
        part = part.strip()
        if "-" in part:
            start_str, end_str = part.split("-")
            start = int(start_str)
            end = int(end_str)
            rows.extend(range(start, end + 1))
        else:
            rows.append(int(part))
    return sorted(list(set(rows)))

def generate_single_bc_json(vol_file, bc_ref_file, out_dir, json_output_path):
    config = {
        "task": "extract_volume_skin",
        "volumeMesh": str(vol_file),
        "referenceBoundaryList": [str(bc_ref_file)],
        "toleranceList": [TOLERANCE],
        "outFileDir": str(out_dir)
    }
    with open(json_output_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)
    return config

def run_mesh_tool():
    run_env = os.environ.copy()
    run_env["LD_LIBRARY_PATH"] = LD_LIBRARY_PATH
    subprocess.run(
        [MESH_TOOL_PATH, JSON_FILE_NAME],
        env=run_env,
        check=True
    )

def main():
    parser = argparse.ArgumentParser(
        description="Batch extract boundary skin from split volume mesh (one BC per run)"
    )

    parser.add_argument(
        "--row", "-r",
        required=True,
        help="Row numbers to process. Example: 1  or  1,2  or  1-3,5"
    )

    parser.add_argument(
        "--dir", "-d",
        required=True,
        help="Base directory that contains turbo_mesh_vol_split and turbo_mesh_bc_org"
    )

    args = parser.parse_args()

    base_dir          = Path(args.dir).absolute()
    vol_split_dir     = base_dir / "turbo_mesh_vol_split"
    bc_org_dir        = base_dir / "turbo_mesh_bc_orig"
    bc_split_output   = base_dir / "turbo_mesh_bc_split"
    json_file_path    = base_dir / JSON_FILE_NAME
    stats_file        = base_dir / "meshStats.info"

    bc_split_output.mkdir(exist_ok=True)

    with open(stats_file, "w", encoding="utf-8") as f:
        f.write("=" * 80 + "\n")
        f.write("VTK Mesh Statistics: Original vs Extracted Skin\n")
        f.write("=" * 80 + "\n")
        f.write(f"Area change warning threshold: {AREA_CHANGE_THRESHOLD_PERCENT}%\n\n")

    row_list = parse_row_numbers(args.row)
    print("\n===== Parsed row list:", row_list, "====")

    for row in row_list:
        print(f"\n==================================================")
        print(f"Processing ROW {row}")
        print(f"==================================================")

        vol_file = vol_split_dir / f"row_{row}_flux_1_Main.vtu"
        if not vol_file.exists():
            print(f"[WARNING] Volume mesh not found: {vol_file}")
            continue

        print(f"[INFO] Volume mesh: {vol_file.name}")

        bc_files = sorted(bc_org_dir.glob(f"row_{row}_*.vtu"))
        if not bc_files:
            print(f"[WARNING] No BC files found for row {row}")
            continue

        print(f"[INFO] Found {len(bc_files)} BC files")

        for bc_idx, bc_ref in enumerate(bc_files):
            print(f"\n--------------------------------------------------")
            print(f"Processing BC {bc_idx+1}/{len(bc_files)}: {bc_ref.name}")
            print(f"--------------------------------------------------")

            # ========== 原始 BC 信息 ==========
            p_org, c_org = read_vtk_points_cells(bc_ref)
            area_org = compute_surface_area(bc_ref)
            print(f"Original:  Points={p_org}  Cells={c_org}  Area={area_org:.6f}")

            # ========== 运行抽取工具 ==========
            generate_single_bc_json(vol_file, bc_ref, bc_split_output, json_file_path)
            print(f"[INFO] Running MeshTool...")
            run_mesh_tool()

            default_out = bc_split_output / "volume_skin_bc0.vtu"
            if not default_out.exists():
                print(f"[ERROR] No output generated!")
                continue

            # ========== 重命名 ==========
            bc_base_name = bc_ref.stem
            new_name     = f"{bc_base_name}_split.vtu"
            new_file     = bc_split_output / new_name
            default_out.rename(new_file)

            # ========== 抽取后 BC 信息 ==========
            p_new, c_new = read_vtk_points_cells(new_file)
            area_new = compute_surface_area(new_file)
            print(f"Extracted: Points={p_new}  Cells={c_new}  Area={area_new:.6f}")

            # ========== 对比判断 ==========
            cell_changed = c_org != c_new

            area_change_pct = 0.0
            area_changed = False
            if area_org > 1e-12:
                area_change_pct = abs(area_new - area_org) / area_org * 100
                area_changed = area_change_pct > AREA_CHANGE_THRESHOLD_PERCENT

            if cell_changed:
                print(f"[WARNING] BC mesh changed! Cell count mismatch!")
            if area_changed:
                print(f"[WARNING] Area changed significantly! ({area_change_pct:.2f}%)")

            # ========== 写入日志 ==========
            with open(stats_file, "a", encoding="utf-8") as f:
                f.write(f"Row {row} | BC: {bc_ref.name}\n")
                f.write(f"  Original:   Points={p_org}, Cells={c_org}, Area={area_org:.6f}\n")
                f.write(f"  Extracted:  Points={p_new}, Cells={c_new}, Area={area_new:.6f}\n")
                f.write(f"  Area change: {area_change_pct:.2f}%\n")
                if cell_changed:
                    f.write(f"  WARNING: Cell count changed!\n")
                if area_changed:
                    f.write(f"  WARNING: Area changed significantly!\n")
                f.write("-" * 80 + "\n")

            print(f"[OK] Saved: {new_name}")

    print("\n===== All tasks completed successfully! =====")
    print(f"Stats saved to: {stats_file}")

if __name__ == "__main__":
    main()
