#!/bin/bash

## description     : This script creates a test case templated folder
## author          : minghao
## date            : 20220909
## version         : 0.1
#==============================================================================

set -e
#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 caseName \n"
    echo -e "E.g:\n $0 sphere "
    echo -e " $0 rae2822"
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************

if [[ -d $1 ]]; then
    echo "$1 already exists!"
	exit 1
else
	mkdir $1
	cd $1
    mkdir 00_documents
    mkdir 01_reference
    mkdir 02_miscellaneous
	mkdir 03_reports
    /nfs1/scripts/makeRunDir.sh 01-baseline


	date_str=$(date +%Y%m%d-%H%M%S)
	# mkdir run_00-example_"$date_str"

	tree .	> readMe.txt
	echo -e "-----------------------------------------------\n" >> readMe.txt
    echo -e " Case $1 has been created! \n" >> readMe.txt







	echo -e " Recommend to put case description, reference papers, important notes in 00_documents" >> readMe.txt
	echo -e " Recommend to put exp/numrical data in 01_reference" >> readMe.txt
	echo -e " Recommend to put pvscript, excel sheets, any other relevent materials in 02_miscellaneous" >> readMe.txt
	echo -e " Recomment to put reports, conclusive notes in 03_reports" >> readMe.txt

	echo -e "\n Please use makeRunDir.sh to make(or add) new run directories" >> readMe.txt
	echo -e " tpye 'makeRunDir.sh -h' for help" >> readMe.txt

	# echo -e "\n Finally, make sure to copy your dimaxer_run.py and dimaxer_post.py python scripts to every run dir!!!" >> readMe.txt
	echo -e "\n-----------------------------------------------" >> readMe.txt

	cat readMe.txt

	cd -
fi
