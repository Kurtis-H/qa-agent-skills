#!/usr/bin/env bash
# Run one Maestro flow on a booted Android emulator, recording the screen.
#   android-run.sh RUN_DIR CASE_ID cases/TC-05.yaml
# Writes RUN_DIR/results/android/CASE_ID/{junit.xml,video.mp4,*.png} for report.py.
# Free: an emulator on your machine, or reactivecircus/android-emulator-runner in GitHub Actions.
set -euo pipefail
run_dir=$1 case_id=$2 flow=$(realpath "$3")
out="$run_dir/results/android/$case_id"
mkdir -p "$out"
adb shell rm -f /sdcard/qa-run.mp4
# screenrecord stops by itself after 180 s; a flow should be shorter than that.
adb shell screenrecord --bit-rate 4000000 /sdcard/qa-run.mp4 &
rec=$!
sleep 1
status=0
# Run from the case folder so takeScreenshot images land there.
(cd "$out" && maestro test "$flow" --format junit --output junit.xml) || status=$?
adb shell screencap -p /sdcard/qa-end.png && adb pull -q /sdcard/qa-end.png "$out/end.png" || true
adb shell pkill -INT screenrecord || true
wait "$rec" || true
sleep 1
adb pull -q /sdcard/qa-run.mp4 "$out/video.mp4" || echo "no video pulled for $case_id" >&2
exit "$status"
