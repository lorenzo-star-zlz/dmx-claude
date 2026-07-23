#!/bin/bash

#
##************************ Help ****************************
#_display_usage(){
#    echo -e "\nUsage: \n$0 [args]
#    \n Optional args*
#    arg1*: short or full info (default short)  \n"
#    }
#
#
#if [[ $# -gt 3 || ( $@ == "--help" ) || $@ == "-h" ]]; then
#    _display_usage
#    exit 0
#fi
#
##************************ Main ****************************
#
#echo "Date is : " $(date)
#
#
#if [[ $1 == "full" ]]; then
#    for i in {21..28}
#    do
#          echo -e "\nNode 0"$i" GPU Info ----------------------------------------------------\n "
#          ssh node0"$i" "/nfs1/scripts/getDmxProcess2.sh"
#          #ssh node0"$i" "ps -ef | grep dmxsol | grep -v grep"
#          # ssh node0"$i" "ps -p $(pidof dmxsol | sed s#\ #,#g) -o pid,lstart,etime,cmd"
#    done
#
#else

for i in {21..36}
do
      echo -e "\n---------- Node 0$i Disk Info ----------------------------------------------------\n "
      ssh node0"$i" "df -h /data2 && echo -e '\n---------- Cases Info ----------------------------------------------------' &&du -hs /data2/dmx*/* | sort -h &&du -hs /data3/dmx*/* | sort -h"

      #echo -e "\nNode 0"$i" /data2/ Case Info ----------------------------------------------------\n "
      #ssh node0"$i" "du -hs /data2/dmxSol2023_*/* | sort -h"


done

echo -e "\n***************************************************************************** "
echo -e "************* Disk Info NFS 2-4 **********************************************\n "

for n in {2..4}
do
    echo -e "\n---------- NFS "$n" Disk Info ----------------------------------------------------"
    df -h /nfs"$n"
    echo -e '\n---------- Cases Info ----------------------------------------------------'
    du -hs /nfs"$n"/dmxSol2023_*/* | sort -h

done
echo -e "\n****************************************************************************\n "

echo -e "\n\nEnd!\n \n"
