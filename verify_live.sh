#!/usr/bin/env bash
# GitHub Pages가 켜진 뒤 허브 + 단어장 URL 라이브 검증 스크립트
BASE="https://edutechwang-ctrl.github.io/vocab-apps"
paths=("" "sky-976/" "hsk4-1000/" "hsk5-810/" "hsk5-785/" "sky-1/" "sky-2/" "sky-3/" "sky-4/" "sky-5/" "sky-6/")
fail=0
for p in "${paths[@]}"; do
  url="$BASE/$p"
  out=$(curl -s -L -o /dev/null -m 90 -w '%{http_code}|%{content_type}|%{size_download}' "$url")
  IFS='|' read -r code ctype size <<< "$out"
  mark="OK"
  if [ "$code" != "200" ] || ! echo "$ctype" | grep -qi 'text/html'; then mark="FAIL"; fail=1; fi
  printf '%-4s %s  %-28s %10s bytes  %s\n' "$mark" "$code" "$ctype" "$size" "$url"
done
exit $fail
