#!/bin/bash

## description     : This script gets the GPU info
## author		   : minghao
## date            : 20221110
## version         : 0.1
#==============================================================================


#************************ Help ****************************
_display_usage(){
    echo -e "\nUsage: \n$0 [args]
    arg1: solns_dir
    \n Optional args*
    arg2*: Number_of_files_to_be_kept (default 5)  \n"
    }

if [[ $# -eq 0 || $# -gt 3 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************

if [[ ! -d $1 ]]; then
	echo -e "$1 does not exist!!! Please check your input ... \n"
	exit 1
fi


totSolnNo=$(ls -lrth $1/*dmh.dat | wc -l);
echo -e "Total number of solns in "$1 " is $totSolnNo \n"

echo -e "\n----------------Size befor cleaning-----------------------"
du $1 -hs

keepLatestNo=3

if [[ $2 =~ ^[0-9]+$ ]]; then
    keepLatestNo=$2
fi

for ((i=0; i<$((totSolnNo-keepLatestNo));i++ ))
do
	rm $1/$i-*.dat

    if [[ -f "$1/soln_$i.vtu" ]]; then
    rm $1/soln_$i.vtu
    fi


    if [[ -f "$1/$i-*.dmh.ave.dat" ]]; then
    rm $1/$i-*.dmh.ave.dat
    fi

done

echo -e "\n----------------Size after cleaning-----------------------"
du $1 -hs

echo -e "\nOnly the following solns are kept in $1 \n"
ls -lrth $1
