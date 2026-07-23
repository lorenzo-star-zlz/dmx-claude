#!/bin/bash


set -e
#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 \n"
    echo -e "Description: sync mingWinPC C/Documents/00_working/ to server /nfs1/temp_lmh_file_transfer/fromMingWinPC"
    echo -e "             sync server /nfs1/temp_lmh_file_transfer/toMingWinPC to mingWinPC P/03-fromServer\n"
    }

if [[ ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************

date_str=$(date +%Y%m%d-%H%M%S)

echo -e "Time is : $(date +%Y%m%d-%H:%M:%S) \n"

echo -e "sync mingWinPC C/Documents/00_working/ to server /nfs1/temp_lmh_file_transfer/fromMingWinPC\n"

time rsync -avpz --delete /home/mobaxterm/MyDocuments/00_working/ -e 'ssh  -p 20022' ps@sc.dimaxer.com:/nfs1/temp_lmh_file_transfer/fromMingWinPC

echo -e "\n----------------------------------------------------------------------------------------\n"


echo -e "sync server /nfs1/temp_lmh_file_transfer/toMingWinPC to mingWinPC P/03-fromServer\n"
#time rsync -avpz --delete -e 'ssh  -p 20022' ps@sc.dimaxer.com:/nfs1/temp_lmh_file_transfer/toMingWinPC/ /mnt/p/03-fromServer
time rsync -avpz -e 'ssh  -p 20022' ps@sc.dimaxer.com:/nfs1/temp_lmh_file_transfer/toMingWinPC/ /mnt/p/03-fromServer

echo -e "End\n"

# copy from qinghua
# rsync -avPz -e 'ssh  -p 2230' ps@166.111.57.28:/data2/lmh .
