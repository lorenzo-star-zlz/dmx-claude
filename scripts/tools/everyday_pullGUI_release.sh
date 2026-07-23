#!/bin/bash

# ----------change log-------------------
#2025.11.19 change mainReleasePath to Release_Dimaxer_2025.09.rc2

cd /nfs1/GUI_installer


mainRelPath="oss://rankyee-data-cfd1/GUI_Installer/dev/Release_Dimaxer_2025.09.rc2"

echo "-----------------All Aviable Version List----------------------------"
echo $mainRelPath
/nfs1/Tools/ossutil64 ls $mainRelPath | sort | grep release | grep -v Linux | awk -F '-' '{print $NF}'

echo "---------------------------------------------------------------------"

latest_build_id=$(/nfs1/Tools/ossutil64 ls $mainRelPath | sort | grep release | grep -v Linux | awk -F '-' '{print $NF}' | tail -n 1 | cut -d . -f1)
build_id=$latest_build_id

if [[ $# -eq 1 ]]; then
    build_id=$1
fi

echo Selected version is : $build_id

download_filename=$(/nfs1/Tools/ossutil64 ls $mainRelPath | awk '{print $NF}' | grep Win64"\-${build_id}" | grep -v "release")

echo "windows mod $download_filename"
#echo $(basename $download_filename)

if [[ ! -f $(basename $download_filename) ]]; then
echo -e "Downloading $download_filename ... \n"
/nfs1/Tools/ossutil64 cp $download_filename .
fi

# oss://rankyee-data-cfd1/GUI_Installer/dev/release-Dimaxer-dev-Linux64-6143.7z
download_filename2=$(/nfs1/Tools/ossutil64 ls $mainRelPath | awk '{print $NF}' | grep Linux64"\-${build_id}".7z)

echo "linux release $download_filename2"

if [[ ! -f $(basename $download_filename2) ]]; then
echo -e "Downloading $download_filename2 ... \n"
/nfs1/Tools/ossutil64 cp $download_filename2 .
fi

# oss://rankyee-data-cfd1/GUI_Installer/dev/release-Dimaxer-dev-Win64-6143.7z
download_filename3=$(/nfs1/Tools/ossutil64 ls $mainRelPath | awk '{print $NF}' | grep release | grep Win64"\-${build_id}".7z)
echo "windows release $download_filename3"

if [[ ! -f $(basename $download_filename3) ]]; then
echo -e "Downloading $download_filename3 ... \n"
/nfs1/Tools/ossutil64 cp  $download_filename3 .
fi
