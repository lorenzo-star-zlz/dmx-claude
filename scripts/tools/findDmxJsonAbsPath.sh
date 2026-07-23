#!/bin/bash

find /data* /nfs* -type f -name $1

# echo $jsonAbsPath | sed 's/ /\n/g'
# jsonDir=$(dirname $jsonAbsPath)
# echo $jsonDir | sed 's/ /\n/g'

#for i in {21..28}
#do
      # echo -e "\nNode 0"$i" GPU Info ----------------------------------------------------\n "
#      ssh node0"$i" "find /data2/dmxSol2023_* -type f -name $1"
#done
