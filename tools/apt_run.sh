#!/bin/bash
# Reconstruct locally named lists and request simulated, conservative upgrades.
# Files are written only in the task directory created by apt_replay.py.
set -euo pipefail
export LC_ALL=C
case "$PWD" in *'"'*|*\\*) echo 'Choose a plain work path.' >&2; exit 2;; esac
export APT_CONFIG="$PWD/apt.conf"
mkdir -p lists/partial archives/partial empty
: > blank
cat > apt.conf <<CONF
APT::Architecture "amd64";
#clear APT::Architectures;
APT::Architectures { "amd64"; };
Dir::Etc::parts "$PWD/empty";
Dir::Etc::main "$PWD/blank";
Dir::Etc::sourcelist "$PWD/list";
Dir::Etc::sourceparts "$PWD/empty";
Dir::Etc::preferences "$PWD/blank";
Dir::Etc::preferencesparts "$PWD/empty";
Dir::State::lists "$PWD/lists";
Dir::State::status "$PWD/status";
Dir::State::extended_states "$PWD/blank";
Dir::Cache::archives "$PWD/archives";
Dir::Cache::pkgcache "";
Dir::Cache::srcpkgcache "";
Dir::Log "$PWD/";
APT::Get::Always-Include-Phased-Updates "true";
APT::Get::Upgrade-Allow-New "false";
CONF
extra=()
if [ -e allow-new ]; then
  extra=(--with-new-pkgs)
  echo EXPANDED
fi
echo "VERSION $(apt-get --version | head -1)"
for group in */group; do
  sub=${group%/group}
  read -r suite scope < "$group"
  echo "deb http://archive.invalid/ubuntu $suite main" > list
  echo "deb http://archive.invalid/ubuntu $suite-security main" >> list
  if [ "$scope" = both ]; then echo "deb http://archive.invalid/ubuntu $suite-updates main" >> list; fi
  dest="lists/archive.invalid_ubuntu_dists_$suite"
  profiles=(minimal server)
  if [ -e "$sub/genericcloud" ]; then profiles=(genericcloud); fi
  oldbase=''
  while read -r k sec upd base; do
    for part in base security updates; do
      id=$sec
      suffix="-$part"
      if [ "$part" = base ]; then
        if [ "$base" = "$oldbase" ]; then continue; fi
        id=$base
        oldbase=$base
        suffix=''
      fi
      if [ "$part" = updates ]; then
        if [ "$scope" = security ]; then continue; fi
        id=$upd
      fi
      if [ -f unabridged ]; then
        cp "$sub/$id.Packages" "${dest}${suffix}_main_binary-amd64_Packages"
        continue
      fi
      awk 'NR==FNR {gsub(/\036/,"\n"); rec[NR]=$0; next}
           {for (i=1;i<=NF;i++) {if (!($i in rec)) exit 3; print rec[$i] "\n"}}' "$sub/$part.cards" "$sub/$id.ids" > "${dest}${suffix}_main_binary-amd64_Packages"
    done
    for profile in "${profiles[@]}"; do
      cp "$sub/$profile" status
      echo "BEGIN $k $profile"
      apt-get --simulate "${extra[@]}" upgrade > plan
      if grep -q '^Remv ' plan; then echo 'Unexpected removal' >&2; exit 4; fi
      awk '/^Inst / {
             if ($3 ~ /^\[/ && $4 ~ /^\(/) {print $2 "=" substr($4,2); next}
             if ($3 ~ /^\(/) {print "NEW " $2 "=" substr($3,2); next}
             exit 5
           }
           / upgraded, / {print "COUNTS", $1, $3, $6, $10}' plan
      echo "DONE $k $profile"
    done
  done < "$sub/cases"
done
echo 'COMPLETE'
