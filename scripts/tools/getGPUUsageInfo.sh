#!/bin/bash

## description     : This script gets the GPU info
## author		   : minghao
## date            : 20220716
## version         : 0.1
#==============================================================================


#************************ Help ****************************
_display_usage(){
    echo -e "\nUsage: \n$0 [args]
    arg1: log file
    \n Optional args*
    arg2*: sampleNo (optional, recommand 200)
    arg3*: keyword [summary(default)/details] \n"
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************


echo -e "\n------------GPU Efficiency----------------\n"

sampleNo=$(ack usage $1 | wc -l);
echo -e "Total number of GPU efficiency info pieces $sampleNo"


if [[ $2 =~ ^[0-9]+$ ]]; then
    sampleNo=$2
fi


# get average efficiency
ack usage $1 | tail -n $sampleNo | awk '{sum += $5} END {printf "sampleNo = %.f; Average = %3.1f\n",NR,sum/NR}'

# get maximum efficiency
ack usage $1 | tail -n $sampleNo | awk 'BEGIN{ max = 0} {if ($5 > max) max = $5; fi} END{printf "sampleNo = %.f; Max = %.1f\n",NR,max}'

# get minimum efficiency
ack usage $1 | tail -n $sampleNo | awk 'BEGIN{min = 65535} {if ($5 < min) min = $5;fi} END{printf "sampleNo = %.f; Min = %.1f\n",NR,min}'

# get digest time
digestTime=$(ack b2digest $1 | head -n 2 | tail -n 1 | awk '{print $3}')

echo -e "\n---------------Wall Time per Digest Report---------------\n"

ack -n b2digest $1 | tail -n $sampleNo | awk 'NR==1{tmp=$NF} NR>1{print NR, $3, $NF-tmp; tmp=$NF}' | awk '{sum += $3} END {printf "sampleNo = %.f; AveTime per "'$digestTime'" digest time = %3.1f s\n",NR,sum/NR}'

if [[ $# -eq 3 && $3 == "details" ]]; then
    ack -n b2digest $1 | tail -n $sampleNo | awk 'NR==1{tmp=$NF} NR>1{print NR, $3, $NF-tmp; tmp=$NF}' | awk '{sum += $3} {print }END {printf "sampleNo = %.f; AveTime per "'$digestTime'" digest time = %3.1f s\n",NR,sum/NR}'
fi

ack -n b2digest $1 | tail -n $sampleNo | awk 'NR==1{tmp=$NF} NR>1{print NR, $3, $NF-tmp; tmp=$NF}' | awk 'BEGIN{ max = 0} {if ($3 > max) max = $3; fi} END{printf "sampleNo = %.f; MaxTime per digest = %.1f s\n",NR,max}'

ack -n b2digest $1 | tail -n $sampleNo | awk 'NR==1{tmp=$NF} NR>1{print NR, $3, $NF-tmp; tmp=$NF}' | awk 'BEGIN{min = 65535} {if ($3 < min) min = $3;fi} END{printf "sampleNo = %.f; MinTime per digest = %.1f s\n",NR,min}'


echo -e "\n---------------Wall Time per Soln Output Report---------------\n"
firstSoln=$(ack soln.dat.WIP $1 | grep -v "==" | sed -n '2p')
lastSoln=$(ack soln.dat.WIP $1 | grep -v "==" | tail -n 1)

ack -n created. $1 | tail -n $sampleNo | awk 'NR==1{tmp=$NF} NR>1{print NR, $NF-tmp; tmp=$NF}' | awk '{sum += $NF} END {printf "sampleNo = %.f; AveTime per soln output time = %3.2f h\n",NR,sum/NR/3600}'
echo -e "\nfirst  soln is $firstSoln "
echo -e "latest soln is $lastSoln "

grep case_info $1 > temp_solverInfo.json
endSolverTime=$(formatJson.py -f temp_solverInfo.json | grep end_solver | tr -d ',' | awk '{print $NF}')
rm temp_solverInfo.json


echo -e "\n---------------Summary Report---------------\n"
ack -n b2digest $1 | awk 'NR==1{initT=$NF} END {print "Simulation End Time:", "'$endSolverTime'", "s;", "\nAlready run: " $3 " s;", NR, "digests;", "Spent Wall Time " ($NF-initT)/3600 " h" ,
"\nLeft time: " '$endSolverTime' - $3 " s;", "\nEst. Left Wall Time: "  ('$endSolverTime' - $3)*($NF-initT)/3600/$3 " h" } '
