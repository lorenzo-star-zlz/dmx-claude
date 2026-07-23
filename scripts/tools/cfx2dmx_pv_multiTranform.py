from paraview.simple import *
paraview.simple._DisableFirstRenderCameraReset()

# 设置参数
n_transforms = 36  # 您想要创建的transform个数
base_rotation = 360 / n_transforms # 基础旋转角度（单位：度）
id_offset = 0
# 查找源
extractBlock1 = FindSource('ExtractBlock1')
SetActiveSource(extractBlock1)

# 创建transform列表
transform_list = []
for i in range(1+id_offset, n_transforms + id_offset + 1):
    # 创建新的Transform
    transform = Transform(registrationName=f'Transform{i}', Input=extractBlock1)
    transform.Transform = 'Transform'

    # 修改属性
    transform.Transform = 'RotateAroundOriginTransform'
    transform.Transform.Rotate = [0.0, 0.0, base_rotation * i]

    # 添加到列表
    transform_list.append(transform)

# 准备需要合并的所有对象列表
#all_objects = [extractBlock1] + transform_list
all_objects = transform_list

# 创建Group Datasets
groupDatasets1 = GroupDatasets(
    registrationName='GroupDatasets1',
    Input=all_objects
)

# 设置BlockNames（可选，便于识别）
block_names = [f'Transform{i}' for i in range(1, n_transforms + 1)]
groupDatasets1.BlockNames = block_names

# 创建Merge Blocks
mergeBlocks1 = MergeBlocks(
    registrationName='MergeBlocks1',
    Input=groupDatasets1
)
mergeBlocks1.OutputDataSetType = 'Unstructured Grid'
mergeBlocks1.MergePartitionsOnly = 0
mergeBlocks1.MergePoints = 1
mergeBlocks1.Tolerance = 1e-06
mergeBlocks1.ToleranceIsAbsolute = 1


# save data
#SaveData('/nfs5/lmh_ming/stg37/tests.vtu', proxy=mergeBlocks1, PointDataArrays=['Density', 'Pressure', 'Temperature', 'Velocity_0', 'Velocity_1', 'Velocity_2'],
#    FieldDataArrays=['ispatch'],
#    DataMode='Ascii')
