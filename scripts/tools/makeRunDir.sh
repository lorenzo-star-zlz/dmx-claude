#!/bin/bash


set -e
#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 runName userName\n"
    echo -e "E.g:\n $0 01-baseline lmh"
    echo -e " $0 02-lowYplus wyh"
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************

date_str=$(date +%Y%m%d)
#date_str=$(date +%Y%m%d-%H%M%S)

mkdir run_$1_$2_"$date_str"

echo "run_$1_$2_"$date_str" has been made!"

cd run_$1_$2_"$date_str"

#mkdir geomAndMesh
#mkdir initCondition
# touch placeHolder-dimaxer_run.py

tree .

echo -e "IMPORTANT: dmxsol 2023 releases path : /nfs1/dmxsolver2023-releases/"
echo -e "submit the job by command '/nfs1/dmxsolver2023-releases/dmxsol-release-xxxx-xxxx xxx.json' "
cd -
