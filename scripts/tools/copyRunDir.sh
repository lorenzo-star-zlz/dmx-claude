#!/bin/bash


set -e
#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 sourceRunDir targetRunName \n"
    echo -e "E.g:\n $0 run_01-yp20_20220913-055417 02-yp30"
    echo -e " $0 run_01-yp20_20220913-055417 03-yp20-highMach"
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************

date_str=$(date +%Y%m%d-%H%M%S)

mkdir run_$2_"$date_str"

echo "run_$2_"$date_str" has been made!"

cd run_$2_"$date_str"

mkdir geomAndMesh
mkdir initCondition
touch placeHolder-dimaxer_run.py

cp ../$1/runCaseInput.tar.gz .
cp ../$1/runCaseScripts.tar.gz .

untarRunCase.sh

rm *gz

tree .

echo -e "IMPORTANT: You should always name your run script to 'dimaxer_run.py'"
echo -e " and submit the job by command '(python3 dimaxer_run.py &)' "
cd -
