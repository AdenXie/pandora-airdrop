#!/system/bin/sh
# Apply the usability patches onto a pristine pandora-airdrop checkout.
#   sh optimizations/apply.sh              (patches the repo this directory lives in)
#   sh optimizations/apply.sh /path/repo   (patches another checkout)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=${1:-$here/..}
cd "$root" || exit 1
for p in "$here"/0*.patch; do
 echo "== ${p##*/}"
 patch -p1 -i "$p" || exit 1
done
echo "done - rebuild with: python3 package.py"
