from paraview.simple import *
import os
paraview.simple._DisableFirstRenderCameraReset()

# ===================== 在这里配置你要遍历的 (row_num, n_transforms) 组合 =====================
parameter_list = [
    (1, 32),   # 第1组：row1，32片
    (2, 28),   # 第2组：row2，28片
    (3, 50)  # 按需添加
]

# 工作目录（已修正拼写 fullAnnulusMesh）
workDir = '/nfs3/dmx-users/czl_cases/dmx-19208/bin/cases/E3compressor/all_vtus/'

# 遍历所有参数组合
for row_num, n_transforms in parameter_list:
    print(f"\n==================================================")
    print(f"正在处理：row_num = {row_num}, 叶片数 = {n_transforms}")

    # 基础旋转角度
    base_rotation = 360 / n_transforms
    id_offset = 0

    # 输入 / 输出文件
    inputFile = workDir + f'row_{row_num}_flux_1_Main.vtu'
    outputFile = workDir + f'fullAnnulus_row{row_num}_n{n_transforms}_Main.vtu'
    print(f"输入文件：{inputFile}")
    print(f"输出全环文件：{outputFile}")

    # 读取VTU
    extractBlock1 = XMLUnstructuredGridReader(
        registrationName=f'singlePathVol_row{row_num}.vtu',
        FileName=[inputFile]
    )
    SetActiveSource(extractBlock1)

    # 创建旋转阵列
    transform_list = []
    for i in range(1 + id_offset, n_transforms + id_offset + 1):
        transform = Transform(registrationName=f'Transform_{row_num}_{i}', Input=extractBlock1)
        transform.Transform = 'RotateAroundOriginTransform'
        transform.Transform.Rotate = [0.0, 0.0, base_rotation * i]
        transform_list.append(transform)

    # 分组 + 合并块
    all_objects = transform_list
    groupDatasets1 = GroupDatasets(registrationName=f'Group_{row_num}', Input=all_objects)
    mergeBlocks1 = MergeBlocks(registrationName=f'Merge_{row_num}', Input=groupDatasets1)
    mergeBlocks1.OutputDataSetType = 'Unstructured Grid'
    mergeBlocks1.MergePartitionsOnly = 0
    mergeBlocks1.MergePoints = 1
    mergeBlocks1.Tolerance = 5e-05
    mergeBlocks1.ToleranceIsAbsolute = 1

    # 保存全环文件
    SaveData(outputFile, proxy=mergeBlocks1)

    # ===================== 清理内存，防止崩溃 =====================
    Delete(mergeBlocks1)
    Delete(groupDatasets1)
    for t in transform_list:
        Delete(t)
    Delete(extractBlock1)
    del mergeBlocks1, groupDatasets1, transform_list, extractBlock1

print(f"\n✅ 所有 row 全环拼接完成！")
