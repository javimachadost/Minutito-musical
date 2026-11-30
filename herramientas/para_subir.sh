#!/usr/bin/env bash
# Copias livianas (< 3,7 MB, HEVC) de los vídeos aprobados, para subirlos a YouTube y TikTok desde el navegador.
# Uso: [SUFIJO=" (liviano)"] herramientas/para_subir.sh <carpeta_salida> <vídeo.mp4> [más vídeos…]
# La calidad visual es prácticamente la misma (la pizarra se comprime muy bien); Instagram usa el original.
set -uo pipefail
out_dir="$1"; shift; mkdir -p "$out_dir"
for in in "$@"; do
  out="$out_dir/$(basename "${in%.*}")${SUFIJO:-}.mp4"
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$in")
  kbps=$(python3 -c "print(int((3.5*1000*1000*8/$dur - 96000)/1000))")
  ffmpeg -loglevel error -y -i "$in" -c:v libx265 -preset fast -b:v ${kbps}k \
    -x265-params "vbv-maxrate=$((kbps*2)):vbv-bufsize=$((kbps*4)):log-level=error" \
    -tag:v hvc1 -pix_fmt yuv420p -c:a aac -b:a 96k -movflags +faststart "$out.tmp.mp4" && mv "$out.tmp.mp4" "$out"
  echo "$out $(stat -c%s "$out" 2>/dev/null || stat -f%z "$out") bytes"
done
