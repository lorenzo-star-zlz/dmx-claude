# change to root
# sudo su

if [[ -f dmxHardwareCheck.log ]];then
    rm dmxHardwareCheck.log
fi

date >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck sys info... \n" >> dmxHardwareCheck.log 2>&1
uname -a >> dmxHardwareCheck.log 2>&1

cat /proc/version >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck cpu info... \n" >> dmxHardwareCheck.log 2>&1

lscpu >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck gpu info... \n" >> dmxHardwareCheck.log 2>&1

lspci | grep -i vga >> dmxHardwareCheck.log 2>&1
nvidia-smi -a >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck network info... \n" >> dmxHardwareCheck.log 2>&1
ifconfig >> dmxHardwareCheck.log 2>&1
ip a l >> dmxHardwareCheck.log 2>&1
ping -c10 www.baidu.com >> dmxHardwareCheck.log 2>&1
iptables -nL --line >> dmxHardwareCheck.log 2>&1


echo -e "\ncheck diskinfo... \n" >> dmxHardwareCheck.log 2>&1
lsblk  >> dmxHardwareCheck.log 2>&1
df -hk >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck memory info... \n" >> dmxHardwareCheck.log 2>&1
free -h >> dmxHardwareCheck.log 2>&1

echo -e "\ncheck installed pack info... \n" >> dmxHardwareCheck.log 2>&1
dpkg -l >> dmxHardwareCheck.log 2>&1
rpm -qa >> dmxHardwareCheck.log 2>&1
