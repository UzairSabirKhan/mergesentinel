#!/usr/bin/env bash
# Ethernet Test rehearsal (D-080, REL-7, FR16.9): install and run msentinel with no network.
#
# Before running: unplug the network cable and turn Wi-Fi off on the defense machine.
# Usage: scripts/ethernet_test.sh <wheelhouse-dir> <repository-to-analyse> [policy-file]
# Build the wheelhouse first, with network: scripts/build_wheelhouse.sh <wheelhouse-dir> linux
# Every command and its exit code are written to a log file in $LOG_DIR (default: $HOME),
# outside the repository, to keep as evidence.
# The repository must be a full (non-shallow) clone with origin/HEAD set, and its default branch
# must list at least one custom rule in ms-config.yaml (step 6 checks that one completed).
set -u

WHEELHOUSE=${1:?usage: ethernet_test.sh <wheelhouse-dir> <repository> [policy-file]}
REPO=${2:?usage: ethernet_test.sh <wheelhouse-dir> <repository> [policy-file]}
POLICY=${3:-policies/architecture.apl}
PYTHON=${PYTHON:-python3.14}
VENV=$(mktemp -d)/ms-offline
LOG="${LOG_DIR:-$HOME}/ethernet_test_$(date +%Y%m%d_%H%M%S).log"

record() {
    echo "\$ $*" | tee -a "$LOG"
    "$@" 2>&1 | tee -a "$LOG"
    local code=${PIPESTATUS[0]}
    echo "exit: $code" | tee -a "$LOG"
    echo | tee -a "$LOG"
    return "$code"
}

echo "Ethernet Test rehearsal $(date -Iseconds) on $(uname -srm)" | tee "$LOG"

echo "1. Confirm the machine is offline" | tee -a "$LOG"
if "$PYTHON" -c 'import socket; socket.create_connection(("1.1.1.1", 53), timeout=3)' 2>/dev/null; then
    echo "ABORT: the network is reachable; disconnect it first." | tee -a "$LOG"
    exit 2
fi
echo "offline: confirmed" | tee -a "$LOG"

echo "2. Install from the wheelhouse only" | tee -a "$LOG"
record "$PYTHON" -m venv "$VENV" || exit 2
record "$VENV/bin/pip" install --no-index --find-links "$WHEELHOUSE" msentinel || exit 2
record "$VENV/bin/msentinel" --version

cd "$REPO" || exit 2
echo "3. Validate the policy file (expect exit 0 valid, 1 errors)" | tee -a "$LOG"
record "$VENV/bin/msentinel" policy check "$POLICY"

echo "4. Retrain on the default branch's history (expect exit 0)" | tee -a "$LOG"
record "$VENV/bin/msentinel" retrain

echo "5. Analyse the current branch (expect exit 0 or 1, never 2)" | tee -a "$LOG"
record "$VENV/bin/msentinel" analyze

echo "6. Analyse again, running the repository's custom rules (expect exit 0 or 1)" | tee -a "$LOG"
record "$VENV/bin/msentinel" analyze --run-custom-rules
if ! tail -n 60 "$LOG" | grep -q ": completed$"; then
    echo "FAIL: no custom rule completed; list one under custom_rules in ms-config.yaml on the" \
         "default branch of the rehearsal repository" | tee -a "$LOG"
    exit 2
fi

echo "Log written to $LOG"
