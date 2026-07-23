#!/bin/bash

cd /nfs1/GUI_installer

latest_build_id=$(/nfs1/Tools/ossutil64 ls oss://rankyee-data-cfd1/GUI_Installer/ | sort | grep release | grep -v linux | awk -F '-' '{print $NF}' | tail -n 1 | cut -d . -f1)
build_id=$latest_build_id

if [[ $# -eq 1 ]]; then
    build_id=$1
fi

echo $build_id



download_filename=$(/nfs1/Tools/ossutil64 ls oss://rankyee-data-cfd1/GUI_Installer/ | awk '{print $NF}' | grep "${build_id}" | grep -v "release")

echo "windows mod $download_filename"
#echo $(basename $download_filename)

if [[ ! -f $(basename $download_filename) ]]; then
echo -e "Downloading $download_filename ... \n"
/nfs1/Tools/ossutil64 cp $download_filename .
#aws s3 ls s3://rankyee-data-cfd1/GUI_Installer/$download_filename
#aws s3 cp s3://rankyee-data-cfd1/GUI_Installer/$download_filename .
#rm 00_latestWinGUI/*
#cp $download_filename 00_latestWinGUI
fi


download_filename2=$(/nfs1/Tools/ossutil64 ls oss://rankyee-data-cfd1/GUI_Installer/ | awk '{print $NF}' | grep "${build_id}"-linux)

echo "linux release $download_filename2"

if [[ ! -f $(basename $download_filename2) ]]; then
echo -e "Downloading $download_filename2 ... \n"
/nfs1/Tools/ossutil64 cp $download_filename2 .
#aws s3 ls s3://rankyee-data-cfd1/GUI_Installer/$download_filename2
#aws s3 cp s3://rankyee-data-cfd1/GUI_Installer/$download_filename2 .
fi


download_filename3=$(/nfs1/Tools/ossutil64 ls oss://rankyee-data-cfd1/GUI_Installer/ | awk '{print $NF}' | grep release | grep "${build_id}".7z)
echo "windows release $download_filename3"

if [[ ! -f $(basename $download_filename3) ]]; then
echo -e "Downloading $download_filename3 ... \n"
/nfs1/Tools/ossutil64 cp  $download_filename3 .
#aws s3 ls s3://rankyee-data-cfd1/GUI_Installer/$download_filename3
#aws s3 cp s3://rankyee-data-cfd1/GUI_Installer/$download_filename3 .
fi
