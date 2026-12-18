#!/usr/bin/env bash
# Run with bash run.sh in a disposable local environment with Git and Foundry.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
forge="${FORGE:-forge}"
command -v "$forge" >/dev/null || forge="$HOME/.foundry/bin/forge"
"$forge" --version
old=40a2dd375e560d3bfba69e4d65e7db8e5f69d04a
new=b7ddb5545e9c24c8c3e27eae71484b0a63774df5
work=$(mktemp -d)
echo "Temporary workspace: $work"
git clone -q --no-checkout https://github.com/kassandraoftroy/lean-account.git "$work/lean"
cd "$work/lean"
git checkout -q --detach "$old"
git submodule update -q --init --depth 1 lib/account-abstraction lib/forge-std lib/lean-sphincs lib/openzeppelin-contracts
cp "$here/Profile.sol" test/Profile.sol
"$forge" build --quiet test/Profile.sol
cp out/Profile.sol/Profile.json test/fixtures/Previous.json
git checkout -q --detach "$new"
test "$(git rev-parse HEAD^)" = "$old"
git diff --exit-code "$old" "$new" -- lib foundry.toml test/fixtures/kat.json
cp "$here/Restore.t.sol" test/Restore.t.sol
"$forge" test --match-path test/Restore.t.sol -vv
