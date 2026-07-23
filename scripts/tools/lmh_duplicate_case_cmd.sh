#!/bin/bash
BASE_DIR=$(dirname "$(readlink -f "$0")")
echo $BASE_DIR
echo "note $1 $2 cannot have / in the end! "

source_dir=$1/
target_dir=$2

scr_case_name=$(basename "$source_dir")
tag_case_name=$(basename "$target_dir")
echo $scr_case_name
echo $tag_case_name

rsync -avPz --include='obj/' --include='obj/**' --include='task/' --include='task/*' --include='*.json' --include='*.info' --include='*.log' --include='*.xml' --exclude='*' $source_dir $target_dir
#find $2 -type f -exec sed -i s#$scr_case_name#$tag_case_name#g {}
