#!/usr/bin/python3


"""
Created on Sun Aug  6 13:41:52 2023

@author: BoyangLiu
"""


#FoundationAdapterPath = r'/nfs4/users/user-template/vmesh_visualization'
#ENV = {'LD_LIBRARY_PATH': '/nfs4/users/user-template/'}

FoundationAdapterPath = r'/nfs4/users/01-oldUsers/user-024/vmesh_visualization'
ENV = {'LD_LIBRARY_PATH': '/nfs4/users/01-oldUsers/user-024/'}

import os
import re
import subprocess
import xml.dom.minidom
import argparse
import json
from multiprocessing import Pool, Lock


def get_dmh_id(a: str):
    temp = re.match(r'(\d+)-.*\.dmh(\.ave)?\.dat$', a, flags=re.I)
    if temp:
        return int(temp.group(1))


def get_vtu_id(a: str):
    temp = re.match(r'(\d+)-.*\.vtu$', a, flags=re.I)
    if temp:
        return int(temp.group(1))


def derived_vtu(file, GeomPath, SolnPath, OutputPath, output_type, k):
    json_data = {}
    json_data['dmh_file'] = GeomPath
    json_data['dat_file'] = os.path.join(SolnPath, file)
    json_data['vtu_dir'] = OutputPath
    temp = re.match(r'(\d+)-.*\.dmh(\.ave)?\.dat$', file, flags=re.I)
    if temp.group(2):
        json_data['base_name'] = f'{temp[1]}-ave'
        json_path = os.path.join(OutputPath, f'convert_dat_to_vtu_{temp[1]}-ave.json')
    else:
        json_data['base_name'] = f'{temp[1]}'
        json_path = os.path.join(OutputPath, f'convert_dat_to_vtu_{temp[1]}.json')
    json_data['output_option'] = f'-{output_type}'
    json_data['order'] = int(k)

    json_data = {
        "core": {
        "is_serial": False,
        "work_dir": "./cases/post08045",
        "task": "convert_dat_to_vtu",
        "case_name": ""
        },
        "convert_dat_to_vtu": json_data
    }

    with open(json_path, 'w') as w:
        json.dump(json_data, w)

    stdin = [FoundationAdapterPath, json_path]
    print(f'derive {file}')
    p = subprocess.Popen(stdin, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding='utf-8', env=ENV)
    out,err = p.communicate()
    os.remove(json_path)
    if err:
        print(err + out)


def create_pvd(SolnPath, vtuname, vtulist, idlist):
    doc = xml.dom.minidom.Document()
    root = doc.createElement('VTKFile')

    # set attributes
    root.setAttribute('type', 'Collection')
    root.setAttribute('version', '0.1')
    root.setAttribute('byte_order', 'LittleEndian')

    # Append
    doc.appendChild(root)

    # create sub node Collection
    nodeCol  = doc.createElement('Collection')

    for file in vtulist:
        _id = get_vtu_id(file)
        if not _id:
            _id = get_dmh_id(file)
        if not idlist or _id in idlist:
            elem = f'DataSet timestep="{_id}" group="" part="0" file="{file}"'
            nodeElem = doc.createElement(elem)
            nodeCol.appendChild(nodeElem)

    # write col to root
    root.appendChild(nodeCol)

    # write xml file
    pvdname = f'ins-{vtuname}.pvd'
    with open(os.path.join(SolnPath, pvdname), 'w') as fp:
        doc.writexml(fp, indent='\t', addindent='\t', newl='\n', encoding="utf-8")
    print (f'{pvdname} is written')



if __name__ == '__main__':
    # ------------------------------Usage Help ----------------------------------------
    parser = argparse.ArgumentParser(description='Post-process python script')
    parser.add_argument('-s','--soln-dir',type=str, required=True, help='user specified soln dir')
    parser.add_argument('-g','--geom-path',type=str, required=False, help='user specified .dmh path')
    parser.add_argument('-o','--output-dir',type=str, required=False, help='user specified output dir')
    parser.add_argument('-t','--output-type',type=int, required=False, choices= [1, 2, 3],
                        help='user specified output type\n1: only volume\n2: only boundary\n3: both\ndefault 3')
    parser.add_argument('-k',type=int, required=False, choices= [1, 3, 4],
                        help='user specified order')
    parser.add_argument('-i','--id',type=str, required=False,
                        help=('user specified soln id\nexample:\n\t1-10,12,18'))
    parser.add_argument('-l','--last',type=int, required=False, nargs='?', const=1,
                        help=('user specified the number of last solns'))
    parser.add_argument('-a','--ave',type=int, required=False, choices= [1, 2, 3],
                        help='user specified .dmh.dat type\n1: only .dmh.dat\n2: only .dmh.ave.dat\n3: both\ndefault 3')
    parser.add_argument('-p','--write-pvd-only', required=False, action='store_true', help='Flag to write pvd files only')

    args = parser.parse_args()

    # ----- get solution dir
    SolnPath = os.path.abspath(args.soln_dir)

    # ----- get desired id
    _id = []
    if args.id:
        id_list = args.id.split(',')
        for temp in id_list:
            tmp = [int(x) for x in temp.split('-')]
            if len(tmp) == 2:
                _id += range(tmp[0], tmp[1]+1)
            else:
                _id += tmp

    assert not (args.last and args.id), '--id and --last can not be given at the same time'

    if args.ave:
        ave_type = args.ave
    else:
        ave_type = 3

    # ----- whether derived vtu or not
    if not args.write_pvd_only:
        if not args.geom_path:
            raise ValueError('Error! The .dmh file\'s path is not given.')

        if not args.output_type:
            output_type = 3
        else:
            output_type = args.output_type

        if args.output_dir:
            OutputPath = os.path.abspath(args.output_dir)
            if not os.path.exists(OutputPath):
                os.makedirs(OutputPath)
        else:
            OutputPath = SolnPath

        if not os.path.exists(FoundationAdapterPath):
            raise ValueError('Error! The FoundationAdapter does not exist.')

        filename = os.listdir(SolnPath)
        filelist = []
        for file in filename:
            if os.path.isfile(os.path.join(SolnPath, file)):
                dmh_id = get_dmh_id(file)
                if dmh_id is not None and (not _id or dmh_id in _id):
                    if ave_type == 3:
                        filelist.append(file)
                    elif ave_type == 1 and '.dmh.ave.dat' not in file:
                        filelist.append(file)
                    elif ave_type == 2 and '.dmh.ave.dat' in file:
                        filelist.append(file)

        if len(filelist) == 0:
            raise ValueError('Error! The .dmh.dat file is not in the given directory.')
        filelist.sort(key=get_dmh_id)

        if args.last:
            filelist = filelist[-args.last:]

        GeomPath = os.path.abspath(args.geom_path)
        if not os.path.exists(GeomPath):
            raise ValueError('Error! The .dmh does not exist.')

        if len(filelist) == 1:
            derived_vtu(filelist[0], GeomPath, SolnPath, OutputPath, output_type, args.k)
        else:
            if output_type == 2:
                if len(filelist) < 10:
                    job_num = len(filelist)
                else:
                    job_num = 10
            else:
                if len(filelist) < 4:
                    job_num = len(filelist)
                else:
                    job_num = 4
            p = Pool(job_num)

            for file in filelist:
                p.apply_async(func=derived_vtu, args=(file, GeomPath, SolnPath, OutputPath, output_type, args.k))
            p.close()
            p.join()

        SolnPath = OutputPath

    # ----- get vtu list
    filename = os.listdir(SolnPath)
    filelist = []
    vtu_class = []
    for file in filename:
        if os.path.isfile(os.path.join(SolnPath, file)):
            temp = re.match(r'(\d+)-(.*)\.vtu$', file, flags=re.I)
            if temp:
                filelist.append(file)
                vtu_class.append(temp.group(2))

    #if len(filelist) == 0:
    #    raise ValueError('Error! The .vtu file is not in the given directory.')

    vtu_class = list(set(vtu_class))
    vtulist = [[] for _ in range(len(vtu_class))]
    for file in filelist:
        for i,vtu_name in enumerate(vtu_class):
            if re.match(rf'(\d+)-({re.escape(vtu_name)})\.vtu$', file, flags=re.I):
                vtulist[i].append(file)
                break

    for x in vtulist:
        x.sort(key=get_vtu_id)

    if args.last:
        vtulist = [x[-args.last:] for x in vtulist]

    # ----- write .pvd
    for i,vtu in enumerate(vtulist):
        create_pvd(SolnPath, vtu_class[i], vtu, _id)

    # ----- get dmh.dat list
    filelist = []
    for file in filename:
        if os.path.isfile(os.path.join(SolnPath, file)):
            dmh_id = get_dmh_id(file)
            if dmh_id is not None and (not _id or dmh_id in _id):
                if ave_type == 3:
                    filelist.append(file)
                elif ave_type == 1 and '.dmh.ave.dat' not in file:
                    filelist.append(file)
                elif ave_type == 2 and '.dmh.ave.dat' in file:
                    filelist.append(file)

    if len(filelist) == 0:
        raise ValueError('Error! The .dmh.dat file is not in the given directory.')
    filelist.sort(key=get_dmh_id)

    if args.last:
        filelist = filelist[-args.last:]

    # ----- write .pvd
    create_pvd(SolnPath, f'dmh-{ave_type}', filelist, _id)
