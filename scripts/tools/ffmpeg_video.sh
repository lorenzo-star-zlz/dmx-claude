

cat *.png | ffmpeg -y -framerate 6 -f image2pipe -i - -c:v libx264 -r 30 -pix_fmt yuv420p output.mp4

cat vel*.png | ffmpeg -y -framerate 6 -f image2pipe -i - -c:v libx264 -r 30 -pix_fmt yuv420p -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" output_vel.mp4

ffmpeg -framerate 50/10 -i %d-vel_Pre_Plot.png -r 25 -t 10 -c:v libx264 -pix_fmt yuv420p  -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" -s 4096x2304 output-vel_Pre_Plot.mp4
