#!/bin/bash

# 显示帮助信息
show_help() {
  echo "用法: $0 [选项]"
  echo "选项:"
  echo "  -u, --target-user-dir"
  # echo "  -r, --restart-mongo-flag"
  echo "  -h, --help"

  echo -e "Example: "
  echo -e " $0 -u /data2/dmx-users/dmxTestUser-20242 \n"

}

# 解析参数
parse_arguments() {
  while getopts "u:h" opt; do
    case $opt in
      u) target_user_dir="$OPTARG";;
      # r) restart_mongo_flag=true;;
      h) show_help; exit 0;;
      \?) echo "无效的选项: -$OPTARG" >&2; exit 1;;
    esac
  done
}

# 解析参数
parse_arguments "$@"

if [ $# -eq 0 ]; then
  show_help; exit 1;
fi

# functions
is_numeric() {
  [[ $1 =~ ^[0-9]+$ ]]
}


# Extract the basename
basename=$(basename "$target_user_dir")
#echo $basename
abs_dir=$(dirname "$(readlink -f "$target_user_dir")")
abs_dir_name="$abs_dir"/"$basename"
#echo $abs_dir_name

# Check if the basename only contains 5 digits at the end
if [[ $basename =~ ^[^0-9]*([0-9]{5})$ ]]; then
  # Extract the last 5 digits
  last_five_digits=${BASH_REMATCH[1]}

  # Check if the last 5 digits are within the valid range for an IP port (0-65535)
  if (( $last_five_digits >= 0 )) && (( $last_five_digits <= 65535 )); then
    #echo "True"
    echo "Valid Port No: $last_five_digits"

    echo -e "sync to $abs_dir_name directory. \n"
    rsync -azv --exclude=cases ./server_dmxuser-template/ $abs_dir_name/

    echo -e "\nDimaxer Server has been updated to $abs_dir_name"
    echo -e "\nPlease start daemon port and use corresponding window GUI to connect!!! \n"

  else
    #echo "False1"
    echo "IP Port Number should be in range [00000 65535]"
  fi
else
  #echo "False2"
  echo "Make sure your user directory end with 5 digit IP port number"
  echo -e "Example: /path_to_your_parent_dir/dmxTestUser-20242"
fi
