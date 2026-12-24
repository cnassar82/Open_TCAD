#!/bin/bash
# CI only: start the container on a Mac with packaging/macos/run-docker.command and run an example through the
# page in Chrome.  The launcher runs under the Mac's own bash 3.2; its `open` is replaced by one that writes
# down the address, which must be the one the page test then uses.
set -eu
example=${1:-ucbcmos161}
devices=${2:-nmos_cap}
work=$PWD
mkdir -p "$work/bin" "$HOME/tcad_projects"
rm -f "$work/opened.txt"
printf '#!/bin/bash\nprintf "%%s\\n" "$1" > "%s/opened.txt"\n' "$work" > "$work/bin/open"
chmod +x "$work/bin/open"
/bin/bash --version | head -1
PATH="$work/bin:$PATH" nohup /bin/bash packaging/macos/run-docker.command > launcher.log 2>&1 &
for _ in $(seq 600); do [ -s opened.txt ] && break; sleep 1; done
cat launcher.log
[ -s opened.txt ] || { echo "the launcher did not open the page"; exit 1; }
echo "opened: $(sed 's/#t=.*/#t=.../' opened.txt)"
python3 -m venv "$work/pw"
"$work/pw/bin/pip" install -q playwright
"$work/pw/bin/python" tests/gui/drive_fab.py "$(cat opened.txt)" "$example" out --devices "$devices" --hours 0.6
test -f "$HOME/tcad_projects/$example/runs/fab/report.html"
test -z "$(find "$HOME/tcad_projects" ! -user "$(id -un)" -print -quit)"
