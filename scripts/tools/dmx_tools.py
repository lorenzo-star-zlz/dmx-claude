#!/usr/bin/python3
# -*- coding: utf-8 -*-

import os
import shutil
import logging
import argparse
import re
import glob
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import json
import yaml
import math

class Configs():
    def __init__(self, config_path) -> None:
        self.config_path = config_path
        self.cfg = self._get_config_info()
    def _get_config_info(self):
        return read_yaml(self.config_path)

    def update_config_info(self, args):
        if args.json:
            self.cfg['json_path'] = args.json
        return self.cfg

class GetJsonInfo():
    def __init__(self, json_path) -> None:
        self.json_path = json_path
        self.json_data = self._load_json_data()
        self.soln_path = self._get_solution_path()
        self.farfield_condition = self._get_farfield_condition()

    def _load_json_data(self):
        """Load JSON data from file and handle exceptions."""
        logging.basicConfig(level=logging.INFO)  # Or another preferred configuration
        try:
            with open(self.json_path, 'r') as file:
                return json.load(file)
        except FileNotFoundError:
            logging.error(f"The file {self.json_path} was not found.")
            return {}
        except json.JSONDecodeError:
            logging.error(f"Error decoding JSON in file {self.json_path}.")
            return {}

    def _get_solution_path(self):
        """Determine the solution path based on JSON data."""
        soln_path = self.json_data.get("control", {}).get("soln_output_dir", "")
        if os.path.isabs(soln_path):
            return soln_path
        else:
            return os.path.join(os.path.dirname(self.json_path), soln_path)

    def _get_farfield_condition(self):
        """Retrieve the first farfield condition safely."""
        boundary_info = self.json_data.get("boundary_info", {})
        far_field_conditions = boundary_info.get("far_field_conditions", [])
        if far_field_conditions:
            return far_field_conditions[0]
        else:
            logging.warning("No far field conditions found.")
            return None

    def get_info(self, key=None):
        """
        Retrieve information from the loaded JSON data.

        :param key: The key to retrieve from the JSON data. If None, returns all data.
        :return: The value associated with the key, or the entire JSON data if no key is provided.
        """

        if self.json_data is None:
            print("No JSON data loaded. Call load_json() first.")
            return None

        if key is not None:
            return self.json_data.get(key)
        else:
            return self.json_data



def cal_vector(x1, x2, Y1):
    """
    计算从向量x1到x2所需的旋转轴和角度。

    参数:
    x1, x2: 三维向量，表示起始和目标向量。
    Y1: 二维数组，表示要旋转的向量组。

    返回:
    一个元组，包含旋转后的Y1和旋转角度。
    """
    # 输入验证
    if len(x1) != 3 or len(x2) != 3:
        raise ValueError("x1和x2必须是三维向量。")

    # Normalization
    try:
        x1_unit = x1 / np.linalg.norm(x1)
        x2_unit = x2 / np.linalg.norm(x2)
    except ZeroDivisionError:
        raise ValueError("x1或x2包含零向量，无法进行归一化。")

    # 计算
    cos_theta = np.dot(x1_unit, x2_unit)
    cos_theta = np.clip(cos_theta, -1, 1)
    angle = np.arccos(cos_theta)
    axis = np.cross(x1_unit, x2_unit)



    if np.linalg.norm(axis) == 0:
        return Y1, 0
        raise ValueError("x1和x2线性相关，无法确定旋转轴。")

    # 确保Y1是二维数组，以便进行矩阵乘法
    Y1 = Y1.reshape(-1, 3) if Y1.ndim == 1 else Y1

    k = axis / np.linalg.norm(axis)
    rotation_matrix = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    transform_matrix = np.eye(3) + np.sin(-angle)*rotation_matrix + (1-np.cos(-angle))*(rotation_matrix @ rotation_matrix)
    rotated_Y1 = np.dot(Y1, transform_matrix.T)

    return rotated_Y1, angle


def clear_folder(path):
    """
    清空给定路径下的目录，包括文件和子目录。

    :param path: 需要清空的目录的路径。
    :return: 无返回值。
    :raises PermissionError: 如果没有足够的权限进行操作。
    :raises OSError: 如果发生其他文件系统错误。
    """
    # 权限检查
    if not os.access(path, os.W_OK | os.R_OK | os.X_OK):
        raise PermissionError(f"没有足够的权限访问路径: {path}")

    try:
        for entry in os.listdir(path):
            entry_path = os.path.join(path, entry)

            # 检查是否为符号链接
            if os.path.islink(entry_path):
                # 如果是符号链接，仅删除链接而非链接指向的内容
                os.remove(entry_path)
            elif os.path.isfile(entry_path):
                os.remove(entry_path)
            elif os.path.isdir(entry_path):
                shutil.rmtree(entry_path)

    except OSError as e:
        # 异常处理，例如记录日志或抛出更具体的异常
        raise RuntimeError(f"清理目录时发生错误: {e}") from e

    except Exception as e:
        # 捕获其他意外异常
        raise RuntimeError(f"意外错误: {e}") from e

def read_yaml(yaml_path):
    try:
        with open(yaml_path, 'r') as file:
            # Using yaml.safe_load which is the recommended way to load YAML in PyYAML
            data = yaml.safe_load(file)
    except FileNotFoundError:
        # Correctly catching the exception for a file not being found
        print(f"The file {yaml_path} was not found.")
        data = {}
    except yaml.YAMLError as exc:
        # Catching YAML-specific errors
        print(f"Error parsing YAML in file {yaml_path}: {exc}")
        data = {}
    return data



def get_file_lists(dir_path, postfix, sort=True):
    # 参数验证
    if not os.path.isdir(dir_path):
        raise FileNotFoundError(f"指定的路径 '{dir_path}' 不存在。")
    if not postfix:
        raise ValueError("后缀名（postfix）不能为空字符串。")

    res = []
    try:
        # 使用os.scandir()进行性能优化
        for file_entry in os.scandir(dir_path):
            if file_entry.is_file() and file_entry.name.endswith(postfix):
                res.append(file_entry.name)
    except PermissionError:
        raise PermissionError(f"没有权限访问路径 '{dir_path}'。")

    if sort:
        # 使用更健壮的文件名处理和排序逻辑
        def get_numeric_prefix(file_name):
            try:
                return int(file_name.split('-')[0])
            except ValueError:
                return 0  # 或者根据需求返回一个特定的值，如 None 或字符串原值

        res.sort(key=get_numeric_prefix)

    return res

def get_args():
    parser = argparse.ArgumentParser(description='Trans to time sequential')
    parser.add_argument('-f', '--function', type=str, required=True,
                        choices=['force', 'probe', 'toTS'], help='tool function')
    parser.add_argument('-j','--json', type=str, required=False, help='file path of simulation json, this parameter and dir do not need to be entered simultaneously')
    parser.add_argument('-d','--dir', type=str, required=False, help='dir path of toTS work, this parameter and JSON do not need to be entered simultaneously')
    parser.add_argument('-c','--cfg', type=str, required=False, default='/nfs1/scripts/configs.yaml', help='path of config.yaml, default: /nfs1/scripts/configs.yaml')
    parser.add_argument('-m','--modify', type=str, required=False, help='start time of probe, default: 0')
    return parser.parse_args()



class ProbePost():
    def __init__(self, json_path, cfg, probe_nums, start_id) -> None:
        self.json_path = json_path
        self.probe_geo_path = cfg["probe_geo_path"]
        self.probe_nums = probe_nums
        self.start_id = start_id
        j = GetJsonInfo(self.json_path)
        self.soln_path = j.soln_path
        self.post_dir = cfg["probe_post_dir"]

    def file_delete_rows(self, file_path, deleted_file_path, rows, delta):
        tmp_lines = []
        with open(file_path, "r", encoding='utf-8') as f:
            lines = f.readlines()
            for i in range(len(lines)):
                if i - delta in rows:
                    continue

                tmp_lines.append(lines[i])
        with open(deleted_file_path, "w", encoding='utf-8') as n:
            n.writelines(tmp_lines)

    def file_delet_points(self, file_path, type):
        tmp_lines = []
        with open(file_path, "r", encoding='utf-8') as f:
            lines = f.readlines()
            if type == "geom":
                tmp_lines += lines[0:3]
                for i in range(3, len(lines)):
                    datas = list(map(float, lines[i].split()))
                    if datas[0] > 1.00:
                        continue
                    tmp_lines.append(lines[i])
            elif type == "csv":
                tmp_lines += lines[0:1]
                for i in range(1, len(lines)):
                    datas = list(map(float, lines[i].split(',')[:-1]))
                    if datas[4] > 1.00:
                        continue
                    tmp_lines.append(lines[i])
        with open(file_path, "w", encoding='utf-8') as n:
            n.writelines(tmp_lines)
        if type == "csv":
            self.resort_point_id(file_path)


    def resort_point_id(self, csv_path):
        df = pd.read_csv(csv_path)
        num_rows = len(df)
        new_series = pd.Series(range(1, num_rows + 1))
        df.iloc[:, 0] = new_series
        df.to_csv(csv_path, index=False)



    def get_err_point_ids(self, log_path):
        res = []
        point_pattern = r"Probe can not find point:"
        with open(log_path, "r", encoding='utf-8') as l:
            lines = l.readlines()
            for line in lines:
                if re.findall(point_pattern, line):
                    res.append(int(re.search(r"\d+", line).group()))
        print(f"find error probe: {res}")
        return res

    def remove_error_probe(self):
        if not os.path.isdir(self.post_dir):
            os.mkdir(self.post_dir)
        # clear_folder(self.post_dir)
        new_probe_geo_path = os.path.join(self.post_dir, os.path.basename(self.probe_geo_path))
        print("----------------- start remove error probe in probe_geo_path-----------------")
        point_ids = self.get_err_point_ids(self.json_path[:-4] + 'log')
        self.file_delete_rows(self.probe_geo_path, new_probe_geo_path, point_ids, 2)
        self.file_delet_points(new_probe_geo_path, type="geom")
        probe_csv_lists = get_file_lists(self.soln_path, ".probe.csv")
        print("----------------- start remove error probe in probe.csv-----------------")
        for i in range(self.probe_nums):
            probe_file = os.path.join(self.soln_path, probe_csv_lists[i])
            probe_id, probe_postfix = probe_csv_lists[i].split('-')
            new_probe_id = int(probe_id) + self.start_id
            new_probe_file = os.path.join(self.post_dir, f"{new_probe_id}-{probe_postfix}")
            self.file_delete_rows(probe_file, new_probe_file, point_ids, 0)
            self.file_delet_points(new_probe_file, type="csv")
def get_dir_path(par_dir_path, sub_dir_name):
        res = os.path.join(par_dir_path, sub_dir_name)
        if not os.path.isdir(res):
            os.mkdir(res)
        return res
def split_list_by_groups(list, group_size):
    return [list[i:i+group_size] for i in range(0, len(list), group_size)]

class ToTimeSequential():
    def __init__(self, dir, csv_postfix, cfg) -> None:
        self.dir = dir
        self.csv_postfix = csv_postfix
        self.csv_lists = get_file_lists(self.dir, self.csv_postfix)
        self.work_dir = get_dir_path(self.dir, "TimeSequential")
        self.cfg = cfg
        self.split_level = cfg["split_level"]
        self.group = cfg["group"]

    def trans_to_time_sequential(self, dfs: pd.DataFrame):
        for tag_id, tag_df in dfs.groupby("tag_id"):
            tag_dir = self._get_dir_path(self.work_dir, f"tag_id_{tag_id:02d}")
            for point_id, point_df in tag_df.groupby("point_id"):
                point_df = point_df.sort_values(by=['physical time'])
                csv_path = os.path.join(tag_dir, f'point_{point_id:08d}.csv')
                if not os.path.isfile(csv_path):
                    point_df.to_csv(csv_path, index=False)
                    continue
                target_df = pd.read_csv(csv_path, low_memory=False)
                pd.concat([target_df, point_df], ignore_index=False).to_csv(csv_path, index=False)

    def toTS_process(self):
        if self.cfg["clear"]:
            clear_folder(self.work_dir)
        target_point_id = self.cfg["point_id"]
        print(f"target point id is: {target_point_id}")
        print(f"start to process probe csv in {self.dir}")
        if self.group == -1:
            csv_gruops = [self.csv_lists]
        else:
            csv_gruops = split_list_by_groups(self.csv_lists, self.group)

        for csv_gruop in csv_gruops:
            dfs = [pd.read_csv(os.path.join(self.dir, csv), low_memory=True) for csv in csv_gruop]
            if target_point_id == 0:
                dfs = [pd.read_csv(os.path.join(self.dir, csv), low_memory=True) for csv in csv_gruop]
                # print(dfs)
            elif type(target_point_id) == int:
                dfs = [df.loc[target_point_id -1] for df in dfs]
            elif type(target_point_id) == list:
                target_point_id = [int(i)+1 for i in target_point_id]
                dfs = [df.loc[target_point_id] for df in dfs]
            elif re.match(r'^\d+-\d+$', target_point_id):
                left, right = list(map(int, target_point_id.split('-')))
                dfs = [df.loc[left-1:right-1] for df in dfs]

            self.trans_to_time_sequential(pd.concat(dfs, ignore_index=False))
        print(f"the probe csvs in {self.dir} are trans to time sequential \nresults path: {self.work_dir}")
        return

class ForcePost():
    def __init__(self, json_path, cfg) -> None:
        self.json_path = json_path
        self.cfgs = cfg
        j = GetJsonInfo(self.json_path)
        self.soln_path = j.soln_path
        self.condition = j.farfield_condition
        self.angle = None
        self.force_datas = None
        self.aoa = None

    def cal_reference(self):
        '''
        Calibrate the reference: 0.5*rho*v^2/area
        '''
        press = self.condition["pres_inf"]
        Ma = self.condition["mach_inf"]
        temp = self.condition["temp_inf"]
        rho = press / 287 / temp
        c = math.sqrt(1.4*287*temp)
        velocity = Ma * c
        reference = 0.5 * rho * velocity * velocity
        return reference*self.cfgs["area_ref"]

    def split_df_bc_id(self, df):

        if "bc_id" not in df.columns:
            raise ValueError("输入的DataFrame中缺少'bc_id'列")
        try:
            df_groups = [group for key, group in df.groupby("bc_id")]
        except Exception as e:
        # 对于无法分组的情况，抛出异常或进行其他错误处理
            raise RuntimeError("分组过程中发生错误") from e

        # 检查分组结果，处理边界情况
        if all(group.empty for group in df_groups):
            # 如果所有分组都是空的，可以考虑抛出异常或者返回一个特定的提示信息
            raise ValueError("分组结果为空，可能是输入数据存在问题")

        return df_groups

    def wall_force_process(self):
        force_csvs = get_file_lists(self.soln_path, '.wall_forces.csv')
        self.force_datas = []
        if self.cfgs["wall_bc_id"] == -1:
            for force_csv in force_csvs:
                try:
                #print(os.path.join(self.soln_path, force_csv))
                    force_df = pd.read_csv(os.path.join(self.soln_path, force_csv), low_memory=True)
                    force_df = force_df.iloc[:].sum().to_frame().transpose()
                    self.force_datas.append(force_df.iloc[:].sum().to_frame().transpose())
                except:
                    print(os.path.join(self.soln_path, force_csv))

        # self.force_datas = [pd.read_csv(os.path.join(self.soln_path, force_csv), low_memory=True) for force_csv in force_csvs]
        self.force_datas = pd.concat(self.force_datas, ignore_index=True)

        self.force_datas["force_x"] = self.force_datas["pres_x"] + self.force_datas["visc_x"]
        self.force_datas["force_y"] = self.force_datas["pres_y"] + self.force_datas["visc_y"]
        self.force_datas["force_z"] = self.force_datas["pres_z"] + self.force_datas["visc_z"]

        vector, self.angle = cal_vector(self.cfgs["cd_ref"], self.condition["alpha"], self.force_datas.to_numpy()[:, -3:])
        reference = self.cal_reference()


        self.force_datas["cl"] = np.dot(self.cfgs["cl_ref"], vector.T).T / reference
        self.force_datas["cd"] = np.dot(self.cfgs["cd_ref"], vector.T).T / reference

        result_csv_path = os.path.join(self.soln_path, "wall_force.csv")
        self.force_datas.to_csv(result_csv_path, index=False, encoding='utf-8')
        if self.cfgs["ave"]:
            if type(self.cfgs["average_nums"]) == int:
                if self.cfgs["average_nums"] == -1:
                    ave_force_datas = self.force_datas.iloc[:].mean().to_frame().transpose()
                    ave_file = f"ave_all_wall_force.csv"
                else:
                    n = self.cfgs["average_nums"]
                    ave_file = f"ave_last_{n}_wall_force.csv"
                    ave_force_datas = self.force_datas.iloc[-self.cfgs["average_nums"]:].mean().to_frame().transpose()

            else:
                left, right = list(map(int, self.cfgs["average_nums"].split("-")))
                ave_force_data_columns = range(left, right+1)
                ave_force_datas = self.force_datas.iloc[ave_force_data_columns].mean().to_frame().transpose()
                ave_file = f"ave_range_{left}-{right}_wall_force.csv"
            ave_force_datas.to_csv(os.path.join(self.soln_path, ave_file), index=True, encoding='utf-8')

    def draw_coef_line(self, coef_type, range_type, ref):
        plt.figure(figsize=(16,9))
        if range_type == "total":
            x = self.force_datas["physical time"]
            y = self.force_datas[coef_type]
        elif range_type.isdigit():
            x = self.force_datas["physical time"][-int(range_type):]
            y = self.force_datas[coef_type][-int(range_type):]
        else:
            left, right = list(map(int, range_type.split("-")))
            x = self.force_datas["physical time"][left:right]
            y = self.force_datas[coef_type][left:right]
        if ref:
            plt.axhline(y=self.cf[coef_type], color='black', linestyle='--', linewidth=2, label='Ref Line')
        plt.plot(x, y, color='blue', label=coef_type)
        plt.xlabel('Time / s', fontdict={'fontsize': 22, 'family': 'serif'})
        plt.ylabel(coef_type, fontdict={'fontsize': 22, 'family': 'serif'})
        plt.legend(fontsize=22, loc='best')
        plt.xticks(fontsize=20)
        plt.yticks(fontsize=20)
        plt.grid(True)
        plt.title(f"Ma: {self.condition['mach_inf']} AoA: {round(self.angle, 1)} {coef_type}", fontdict={'fontsize': 22, 'family': 'serif'})
        # plt.title(f"Ma: {self.condition['mach_inf']} {coef_type}", fontdict={'fontsize': 22, 'family': 'serif'})
        plt.savefig(os.path.join(self.soln_path, f"{coef_type}_{range_type}"), dpi=300)
        plt.close()

    def force_process(self):
        self.wall_force_process()
        if self.cfgs["csv_path"]:
            d = DataProcessor(self.cfgs, self.angle)
            self.cf, self.aoa = d.get_exp_datas()
            self.ref = True
        else:
            self.ref = False
        if self.cfgs["draw"]:
            cfs = ["cl", "cd"]
            for cf in cfs:
                self.draw_coef_line(cf, "total", self.ref)
                self.draw_coef_line(cf, str(self.cfgs["draw_nums"]), self.ref)



class DataProcessor:
    def __init__(self, cfgs, angle):
        self.cfgs = cfgs
        self.angle = math.degrees(angle)
    def _check_config_keys(self, required_keys):
        missing_keys = [key for key in required_keys if key not in self.cfgs]
        if missing_keys:
            raise ValueError(f"Missing required configuration keys: {missing_keys}")

    def _read_and_filter_data(self, csv_path, AoA_col, angle, threshold):
        try:
            exp_datas = pd.read_csv(csv_path, low_memory=True)
            filtered_df = exp_datas[abs(exp_datas[AoA_col] - angle) <= threshold]
            return filtered_df
        except Exception as e:
            raise IOError(f"Error reading CSV file: {e}")

    def _get_exp_datas(self):
        # 检查必要的配置项是否存在
        required_keys = ["csv_path", "AoA", "cl", "cd"]
        self._check_config_keys(required_keys)

        threshold = 0.0001

        try:
            exp_data = self._read_and_filter_data(self.cfgs["csv_path"], self.cfgs["AoA"], self.angle, threshold)
        except Exception as e:
            print(f"Error processing data: {e}")
            return {}

        try:
            exp_datas = {"cl": exp_data[self.cfgs["cl"]].tolist()[0], "cd": exp_data[self.cfgs["cd"]].tolist()[0]}
        except KeyError:
            print("Error extracting data columns. Check column names in the configuration.")
            return {}
        return exp_datas
    def get_exp_datas(self):
        self.cf = self._get_exp_datas()
        return self.cf, self.angle

if __name__ == "__main__":
    args = get_args()
    function = args.function
    cfg = Configs(args.cfg)
    cfg = cfg.update_config_info(args)

    if function == "force":
        p = ForcePost(cfg["json_path"], cfg)
        p.force_process()

    elif function == "toTS":
        if cfg["json_path"]:
            dir_path = GetJsonInfo(cfg["json_path"])
            dir_path = dir_path.soln_path
        elif args.dir:
            dir_path = args.dir
        p = ToTimeSequential(dir_path, ".probe.csv", cfg)
        p.toTS_process()

    elif function == "probe":
        start_id = 0
        for json_path, probe_nums in cfg["json_lists"]:

            p = ProbePost(json_path, cfg, probe_nums, start_id)
            p.remove_error_probe()
            start_id += probe_nums
