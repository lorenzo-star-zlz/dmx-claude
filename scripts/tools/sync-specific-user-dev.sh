#!/bin/bash

# 显示帮助信息
show_help() {
  echo "用法: $0 [选项]"
  echo "选项:"
  echo "  -g, --GUI-version"
  echo "  -d, --dmxsol-version"
  echo "  -u, --target-user-dir"
  # echo "  -r, --restart-mongo-flag"
  echo "  -h, --help"
}

# 解析参数
parse_arguments() {
  while getopts "g:d:u:h" opt; do
    case $opt in
      g) gui_version="$OPTARG";;
      d) dmxsol_version="$OPTARG";;
      u) target_user_dir="$OPTARG";;
      # r) restart_mongo_flag=true;;
      h) show_help; exit 0;;
      \?) echo "无效的选项: -$OPTARG" >&2; exit 1;;
    esac
  done
}

# 默认值
gui_version=""
dmxsol_version=""

# 解析参数
parse_arguments "$@"


# functions
is_numeric() {
  [[ $1 =~ ^[0-9]+$ ]]
}

is_latest() {
  [[ $1 = "latest" ]]
}



# check firewall status
# 检查防火墙状态
# ufwstatus=$(sudo ufw status | grep "Status: active")

# if [ -n "$ufwstatus" ]; then
#     echo "防火墙已开启！请关闭防火墙以提高系统访问性能。"
#     echo -e "cmd: sudo ufw disable"
# else
#     #echo "防火墙未开启，系统安全性可能受到影响。"
# fi

# 检查防火墙状态
fwstatus=$(systemctl status firewalld.service | grep "Active: active")

if [ -n "$fwstatus" ]; then
    echo "防火墙已开启！请关闭防火墙"

    echo -e "cmd: sudo systemctl stop firewalld.service"
    exit 10
else
    # echo "防火墙未开启，系统安全性可能受到影响。"

  # 处理解析后的参数

  mkdir -p "$target_user_dir"/bin/solvers/

  if is_numeric $dmxsol_version; then

    if [[ -d /nfs1/dmxsolver2023-releases/dmxsol-$dmxsol_version/ ]];then
      echo "update dmxsol-$dmxsol_version from local files to "$target_user_dir""
      #if [ ! -d "$target_user_dir" ]; then
      #mkdir -p "$target_user_dir"/bin/solvers/
      #fi
      rsync -av /nfs1/dmxsolver2023-releases/dmxsol-$dmxsol_version/ "$target_user_dir"/bin/solvers/
      # cp /nfs1/dmxsolver2023-releases/dmxsol-$dmxsol_version/* "$target_user_dir"/bin/solvers/
    else
      echo "update dmxsol-$dmxsol_version from aws"
      /nfs1/scripts/auto-pull-dmxsol.sh $dmxsol_version
      rsync -avPz /nfs1/dmxsolver2023-releases/dmxsol-$dmxsol_version/ "$target_user_dir"/bin/solvers/
      # exit 2
    fi
  fi

  if is_numeric $gui_version; then

    # gui_linux=$(ls /nfs1/GUI_installer/release-*linux.7z | sort | tail -n 1)
    gui_linux=$(ls /nfs1/GUI_installer/Dimaxer_DEV/release-*Linux64*.7z | grep $gui_version )
    if [[ -f $gui_linux ]];then
      echo "update gui-$gui_version from local files to "$target_user_dir""
      # cp $gui_linux /nfs3/dmx-users/
      7z x -y $gui_linux
      touch ./Dimaxer-Linux64-Release/note.dmxDEV-gui-$gui_version-solver-$dmxsol_version
      mkdir ./Dimaxer-Linux64-Release/bin/interchange_files
      mkdir ./Dimaxer-Linux64-Release/bin/cases
      cp /nfs1/scripts/startDaemonService.sh ./Dimaxer-Linux64-Release/
      cp /nfs1/scripts/runvv.sh ./Dimaxer-Linux64-Release/bin
    else
      echo "DEV GUI $gui_version does not exist, check /nfs1/GUI_installer/Dimaxer_DEV/ folder for aviable version"
      exit 10
    fi
  fi

    if is_latest $gui_version; then
        #gui_linux_latest=$(ls /nfs1/GUI_installer/release-*Linux64*.7z | sort -t'-' -k3,3n | tail -n 1)
        echo "latest...."
        gui_linux_latest=$(ls -lrth /nfs1/GUI_installer/Dimaxer_DEV/release-Dimaxer-Linux64-*.7z | tail -n 1 | awk '{print $NF}')
        echo $gui_linux_latest
	gui_version=$(ls -lrth $gui_linux_latest | grep release-Dimaxer-Linux64 | awk -F '-' '{print $NF}' | tail -n 1 | cut -d . -f1)
	echo $gui_version
        7z x -y $gui_linux_latest
        touch ./Dimaxer-Linux64-Release/note.dmxDEV-gui-$gui_version-solver-$dmxsol_version
        mkdir ./Dimaxer-Linux64-Release/bin/interchange_files
        mkdir ./Dimaxer-Linux64-Release/bin/cases
        cp /nfs1/scripts/startDaemonService.sh ./Dimaxer-Linux64-Release/
        cp /nfs1/scripts/runvv.sh ./Dimaxer-Linux64-Release/bin
    fi



  if [ -d "$target_user_dir" ]; then
    echo "sync to $target_user_dir directory."

    if ls "$target_user_dir"/note.* 1> /dev/null 2>&1; then
        rm "$target_user_dir"/note.*
        #echo "Deleted all files starting with note. in $directory"
    fi
    rsync -av --exclude=cases ./Dimaxer-Linux64-Release/ "$target_user_dir"/
    rm -rf ./Dimaxer-Linux64-Release/

    echo -e "\ndmx-gui-$gui_version-solver-$dmxsol_version has been prepared to $target_user_dir"
    echo -e "\nPlease start daemon port and use corresponding window GUI to connect!!! \n"
  else
    echo "$target_user_dir is not a directory or does not exist."
  fi

fi
