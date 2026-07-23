#!/bin/bash

echo "Date is : $(date)"

for i in {21..29} {31..36} {43..45} {61..68}
do
    echo -e "\nNode 0${i} GPU Info ----------------------------------------------------\n"
    ssh "node0${i}" \
        "/nfs1/scripts/getDmxProcess.sh && echo -e '\n---------- Disk Info ----------------------------------------------------\n' && df -h /data*"
done

echo -e "\n\nEnd!\n"
