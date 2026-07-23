"""
    将指定文件下的csv文件的压力信息计算为系数，并将图象导出
    作者：孙云
    """
# 导入第三方库
import os, glob, time, sys
import pandas as pd
import numpy as np
import json
import argparse
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings("ignore")

def input(args):
    # 将后续计算的所需参数进行提前设定
    try:
        with open(args,'r') as f:
            input_parameter = json.load(f)
    except Exception as reason:
        input_parameter={
            "velocity": 67.02,
            "density": 0.9395,
            "area": 0.13192,
            "exp_cd": [
                0.0303,
                0.0303
            ],
            "exp_cl": [
                2.19401,
                2.19401
            ],
            "alpha": 4.01,
            "delta_t": 1e-05,
            "path": "./test_post",
            "save_path": "./test_post/save_result",
            "cd_vector": [
                1,
                0,
                0
            ],
            "cl_vector": [
                0,
                0,
                1
            ]
        }
        print(reason)
        with open(args,'w') as f:
            json.dump(input_parameter,f,indent=4, ensure_ascii=False)
            print(f"已生成Json模板，请修改模板后，再次提交!")
        raise

    print(f"成功输入参数!")
    return input_parameter

def get_csv(path):
    # 读取文件夹下的所需文件，并按特定规则排序
    # csv_files = [f for f in os.listdir(path)
    #             if f.endswith('.wall_forces.csv')]
    csv_files = sorted(glob.glob(os.path.join(path, '*.wall_forces.csv')),
                    key=lambda x:(x.split(sep='-'))[-1].split(sep='.wall_forces.csv')[0])
    if len(csv_files) == 0:
        print('\n',f"没有 wallforce 类型文件", '\n')
        sys.exit(0)
        return 0
    else:
        print(f"成功找到所需文件，" ,path ,f"文件夹下共{len(csv_files)}份文件！")
        return csv_files

        # print(path + f"\t没有wall_forces文件")


def cal_coefficient(data,input_parameter):
    """根据所导入的系数进行瞬态系数，并计算时均值"""
    name_list = ['BC ID','physical time','pres_x','pres_y','pres_z','visc_x','visc_y','visc_z']
    name_list2 = ['BC ID','physical time','cd','cl']

    data_co = pd.DataFrame(columns=name_list2)
    data_aver = pd.DataFrame(columns=name_list2)

    cd_n = int(''.join(map(str,np.where(np.array(input_parameter['cd_vector'])==1))).split('[')[1].split(']')[0])
    cl_n = int(''.join(map(str,np.where(np.array(input_parameter['cl_vector'])==1))).split('[')[1].split(']')[0])
    data_cx = ((data[name_list[cd_n+2]]+data[name_list[cd_n+5]])/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2))
    data_cz = ((data[name_list[cl_n+2]]+data[name_list[cl_n+5]])/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2))
    # cl = np.array(cfz) * np.cos(alpha / 180 * 3.1415926) - np.array(cfx) * np.sin(alpha / 180 * 3.1415926)
    # cd = np.array(cfz) * np.sin(alpha / 180 * 3.1415926) + np.array(cfx) * np.cos(alpha / 180 * 3.1415926)
    data_cd = data_cz*(np.sin(input_parameter['alpha']/ 180 * np.pi)) + data_cx*(np.cos(input_parameter['alpha']/ 180 * np.pi))
    data_cl = data_cz*(np.cos(input_parameter['alpha']/ 180 * np.pi)) - data_cx*(np.sin(input_parameter['alpha']/ 180 * np.pi))
    data_cd_aver = data_cd.mean()
    data_cl_aver = data_cl.mean()

    # 将压差阻力和粘性阻力进行计算写出文件
    pre_cx = ((data[name_list[cd_n+2]]+data[name_list[cd_n+2]])*0.5/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2)) # 压差阻力
    pre_cz = ((data[name_list[cl_n+2]]+data[name_list[cl_n+2]])*0.5/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2)) # 压差升力
    visc_cx = ((data[name_list[cd_n+5]]+data[name_list[cd_n+5]])*0.5/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2)) # 压差阻力
    visc_cz = ((data[name_list[cl_n+5]]+data[name_list[cl_n+5]])*0.5/
               (0.5*input_parameter['density']*input_parameter['area']*input_parameter['velocity']**2)) # 压差升力
    pre_cd = pre_cz*(np.sin(input_parameter['alpha']/ 180 * np.pi)) + pre_cx*(np.cos(input_parameter['alpha']/ 180 * np.pi))
    pre_cl = pre_cz*(np.cos(input_parameter['alpha']/ 180 * np.pi)) - pre_cx*(np.sin(input_parameter['alpha']/ 180 * np.pi))
    visc_cd = visc_cz*(np.sin(input_parameter['alpha']/ 180 * np.pi)) + visc_cx*(np.cos(input_parameter['alpha']/ 180 * np.pi))
    visc_cl = visc_cz*(np.cos(input_parameter['alpha']/ 180 * np.pi)) - visc_cx*(np.sin(input_parameter['alpha']/ 180 * np.pi))
    pre_cd_aver = pre_cd.mean()
    pre_cl_aver = pre_cl.mean()
    visc_cd_aver = visc_cd.mean()
    visc_cl_aver = visc_cl.mean()
    # 系数进行整合
    data_co = [data_cd,data_cl] #总的cd、cl系数
    data_aver = [data_cd_aver,data_cl_aver] #cd、cl系数的平均

    data_more_co = [pre_cd,pre_cl,visc_cd,visc_cl] # 压差和粘性系数
    data_more_aver = [pre_cd_aver,pre_cl_aver,visc_cd_aver,visc_cl_aver]    # 压差和粘性系数均值
    return data_co, data_aver, data_more_co, data_more_aver

def read_csv(csv_files,input_parameter):
    # 将文件夹内的数据进行读取
    # 并对其进行数据计算
    name_list = ['BC ID','physical time','pres_x','pres_y','pres_z','visc_x','visc_y','visc_z']
    data_list = pd.DataFrame(columns=name_list)
    data_list2 = dict()
    data_co = dict()
    data_aver = dict()
    data_more_co = dict()
    data_more_aver = dict()
    try :
        df1 = pd.read_csv(csv_files[0],header=0,names=name_list,index_col=False)
    except:
        print('\n',f"没有 wallforce 类型文件", '\n')


    for i in csv_files:
        with open(i, 'r') as file:
            df = pd.read_csv(i,header=0,names=name_list,index_col=False)
            # print(df.size())
            data_list = pd.concat(([data_list,df]),ignore_index=True)

    for j in df1['BC ID']:
        # 根据 BC ID 进行数据处理
        BC_name = 'BC_ID_'+str(j)
        data_list2[BC_name]=(data_list.loc[data_list['BC ID']==j])                  # 根据BC_ID划分数据
        data_co[BC_name],data_aver[BC_name], data_more_co[BC_name], data_more_aver[BC_name] = cal_coefficient(data_list2[BC_name],input_parameter)     # 计算对应的系数，并输出时均值
    return data_co,data_aver,data_more_co,data_more_aver

def plot_dat(csv_files,data_co,data_aver,input_parameter):
    # 将计算所得系数与参考系数导出为图片
    tt = []
    for i in csv_files:
        tt.append(i.split('-')[1].split('.wall_forces.csv')[0].split('0000000')[0])
    t = [round(float(num),4) for num in tt]
    plt.figure(figsize=(16*len(data_co.keys()),8*len(data_co.keys())), dpi=500)
    # plt.rcParams['font.sans-serif'] = ['Times New Roman']
    #plt.tick_params(labelsize=30)
    plt.subplots_adjust(left=0.5, bottom=0.85, right=0.7, top=1, wspace=0.3, hspace=0.8)
    plt.tight_layout()
    j = 0
    for i in data_co.keys():
        print(input_parameter['exp_cl'][j])
        plt.subplot(len(data_co.keys()), 2, 2*j+2) # 1行2列，当前是第1个子图
        plt.plot(t, np.array(data_co[i][1]).T, label='cl')
        plt.axhline(y=input_parameter['exp_cl'][j], linestyle="--", color="y")
        plt.axhspan(ymin=input_parameter['exp_cl'][j]*0.99, ymax=input_parameter['exp_cl'][j]*1.01, alpha=0.32)
        if j==0:
            plt.title('Cl',size = 12)
        if j-1 == len(data_co.keys()):
            plt.xlabel('physical time (s)',size = 12)
        # plt.tick_params(labelsize=20)
        plt.legend(loc='best')
        plt.xticks(t[::round(len(t)/5)],t[::round(len(t)/5)],rotation=30)

        plt.subplot(len(data_co.keys()), 2, 2*j+1) # 1行2列，当前是第2个子图
        # plt.ylabel(i,size = 20)
        plt.plot(t, np.array(data_co[i][0]).T, label='cd')
        plt.axhline(y=input_parameter['exp_cd'][j], linestyle="--", color="y")
        plt.axhspan(ymin=input_parameter['exp_cd'][j]*0.99, ymax=input_parameter['exp_cd'][j]*1.01, alpha=0.32)
        if j==0:
            plt.title('Cd',size = 12)
        if j-1 == len(data_co.keys()):
            plt.xlabel('physical time (s)',size = 12)
        plt.ylabel(i,size = 12)
        plt.legend(loc='best')
        # plt.tick_params(labelsize=20)
        plt.xticks(t[::round(len(t)/5)],t[::round(len(t)/5)],rotation=30)
        j += 1
    fig_save_path = input_parameter['save_path']+'/cdcl.png'
    plt.savefig(fig_save_path, bbox_inches = 'tight')
    return 0

def write_csv(data_co,data_aver,data_more_co,data_more_aver,input_parameter):
    """将计算之后的数据整合到一个csv文件中"""
    path = input_parameter['save_path']
    if not os.path.exists(path):
        os.makedirs(path)
        print("Folder created")
    else:
        print(f"将覆盖", path, "路径下文件")
    # a = data_co.keys()
    # print(a)
    # print(pd.DataFrame(data_more_co['BC_ID_6']).T.head())
    with pd.ExcelWriter(path + '/output.xlsx',mode='w') as writer:
        for i in data_co.keys():
            co = pd.concat([pd.DataFrame(data_co[i]).T, pd.DataFrame(data_more_co[i]).T], axis=1)
            aver = pd.concat([pd.DataFrame(data_aver[i]).T, pd.DataFrame(data_more_aver[i]).T], axis=1)
            # print(co.head())
            co.to_excel(writer,sheet_name=i+'_co',header=['cd','cl','pre_cd','pre_cl','visc_cd','visc_cl'],engine='openpyxl')
            aver.to_excel(writer,sheet_name=i+'_aver',header=['cd','cl','pre_cd','pre_cl','visc_cd','visc_cl'],engine='openpyxl')
    return 0

def run():
    # 对计算的数据进行图像输出，以及计算后的数据输出
    input_parameter = input()
    csv_files = get_csv(input_parameter['path'])
    with open('parameter.json','w') as f:
        json.dump(input_parameter,f,indent=4, ensure_ascii=False)
    data_co,data_aver = read_csv(csv_files,input_parameter)
    write_csv(data_co,data_aver,input_parameter)
    plot_dat(csv_files,data_co,data_aver,input_parameter)

if __name__=='__main__':
    # 对计算的数据进行图像输出，以及计算后的数据输出
    parser = argparse.ArgumentParser()
    parser.add_argument('-j', type=str, default = None)
    args = parser.parse_args()
    input_parameter = input(args.j)
    csv_files = get_csv(input_parameter['path'])
    # with open('parameter.json','w') as f:
    #     json.dump(input_parameter,f,indent=4, ensure_ascii=False)
    data_co,data_aver,data_more_co,data_more_aver = read_csv(csv_files,input_parameter)
    write_csv(data_co,data_aver,data_more_co,data_more_aver,input_parameter)
    plot_dat(csv_files,data_co,data_aver,input_parameter)
