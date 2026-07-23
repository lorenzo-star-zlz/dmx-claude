#!/bin/bash

# 显示帮助信息
show_help() {
  echo "用法: $0 [选项]"
  echo "选项:"
  echo "  -g, --GUI-version"
  echo "  -d, --dmxsol-version"
  echo "  -t, --client-tag"
  # echo "  -r, --restart-mongo-flag"
  echo "  -h, --help"
}

# 解析参数
parse_arguments() {
  while getopts "g:d:t:h" opt; do
    case $opt in
      g) gui_version="$OPTARG";;
      d) dmxsol_version="$OPTARG";;
      t) client_tag="$OPTARG";;
      # r) restart_mongo_flag=true;;
      h) show_help; exit 0;;
      \?) echo "无效的选项: -$OPTARG" >&2; exit 1;;
    esac
  done
}


# 默认值
#gui_version=""
#dmxsol_version=""

# 解析参数
parse_arguments "$@"

# 检查必须参数是否被指定
if [ -z "$gui_version" ] || [ -z "$dmxsol_version" ]; then
  echo "错误: 必须指定-g -d -t 参数" >&2
  exit 1
fi

# release_dir=/nfs2/Dimaxer_Client_Server_releases/

# functions
is_numeric() {
  [[ $1 =~ ^[0-9]+$ ]]
}

rm -rf /nfs2/Dimaxer_Client_Server_releases/server_dmxuser-template/ /nfs2/Dimaxer_Client_Server_releases/Dimaxer-Linux64-Release/
rm -rf /nfs2/Dimaxer_Client_Server_releases/client_DimaxerRelease/

#cd /nfs2/Dimaxer_Client_Server_releases/
/nfs1/scripts//sync-specific-user-release.sh -g $gui_version -d $dmxsol_version -u server_dmxuser-template/
rsync -avz /opt/dmx-hpcx/hpcx/ server_dmxuser-template/bin/hpcx

gui_win_file=$(ls /nfs1/GUI_installer/release-*.7z | grep $gui_version | grep -v Linux)
7z x -y -o/nfs2/Dimaxer_Client_Server_releases/ $gui_win_file
rsync -av /nfs2/Dimaxer_Client_Server_releases/DimaxerRelease/ /nfs2/Dimaxer_Client_Server_releases/client_DimaxerRelease/


# pack
packDir=DimaxerRelease_client_"$client_tag"_G"$gui_version"_S"$dmxsol_version"
mkdir $packDir
mv /nfs2/Dimaxer_Client_Server_releases/server_dmxuser-template/  $packDir
mv /nfs2/Dimaxer_Client_Server_releases/client_DimaxerRelease/    $packDir
cp readMe.txt $packDir
cp /nfs1/scripts/updateDimaxerServer.sh $packDir

7z a /nfs2/Dimaxer_Client_Server_releases/$packDir.7z /nfs2/Dimaxer_Client_Server_releases/$packDir

rm -rf /nfs2/Dimaxer_Client_Server_releases/server_dmxuser-template/ /nfs2/Dimaxer_Client_Server_eleases/Dimaxer-Linux64-Release/
rm -rf /nfs2/Dimaxer_Client_Server_releases/client_DimaxerRelease/ /nfs2/Dimaxer_Client_Server_releases/DimaxerRelease/
rm -rf dmx-server-template/

rm -rf /nfs2/Dimaxer_Client_Server_releases/$packDir

#bypy -v upload /nfs2/Dimaxer_Client_Server_releases/$packDir.7z /Dimaxer
