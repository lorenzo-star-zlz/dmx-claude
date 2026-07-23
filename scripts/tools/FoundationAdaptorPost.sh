#!/bin/bash


set -e
#************************ Help ****************************
_display_usage(){
    echo -e "Usage: $0 dmhFile solnDir solnID -1/-2/-3 (ave)\n"
    echo -e "Remember to export LD LIBRARY PATH first \n"
    echo -e "export LD_LIBRARY_PATH=/nfs1/dmxsolver2023-releases/dmxsol-release-af8bc97f-1780/"
    #echo -e "E.g:\n $0 xxx"
    }

if [[ $# -eq 0 || ( $@ == "--help" ) || $@ == "-h" ]]; then
    _display_usage
    exit 0
fi

#************************ Main ****************************


# dmxsolPath=$(echo $LD_LIBRARY_PATH | grep dmxsol)

export LD_LIBRARY_PATH=/nfs1/dmxsolver2023-releases/dmxsol-release-3d8a70c7-1728


dmhFile=$1
solnDir=$2
solnID=$3

datFileBaseName=$(basename $2 .dmh.dat)
datFileDir=$(dirname $2)

if [[ $5 == "ave" ]];then
    datFile=$(ls $solnDir/$solnID-*.dmh.ave.dat)
    defaultName=soln_bc_ave_"$solnID"_id
else
    datFile=$(ls $solnDir/$solnID-*.dmh.dat)
    defaultName=soln_bc_"$solnID"_id
fi

outputDir=$solnDir

# FoundationAdaptor dmhFile datFile outputDir name -1/-2/-3
echo "command is /nfs1/dmxsolver2023-releases/FoundationAdapter $dmhFile $datFile $outputDir $defaultName $4 $5"
/nfs1/dmxsolver2023-releases/FoundationAdapter $dmhFile $datFile $outputDir $defaultName $4
