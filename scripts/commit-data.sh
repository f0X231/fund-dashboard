#!/usr/bin/env bash
# commit + push ข้อมูลใน data/ เฉพาะเมื่อข้อมูลเปลี่ยนจริง
# (last_run.json เปลี่ยนทุกรอบเพราะมีเวลา จึงไม่นับเป็น "ข้อมูลเปลี่ยน")
# ใช้: scripts/commit-data.sh "ข้อความ commit"
# FORCE_META=1: commit แม้เปลี่ยนแค่ last_run.json (ใช้เมื่อการดึงล้มเหลว เพื่อเก็บ error ไว้ใน repo)
set -euo pipefail

message="${1:-data: update}"

git add -A data
if [ -z "${FORCE_META:-}" ] && git diff --cached --quiet -- data ':(exclude)data/meta/last_run.json'; then
  echo "ข้อมูลไม่เปลี่ยน ไม่ commit"
  git reset -q
  echo "changed=false" >> "${GITHUB_OUTPUT:-/dev/null}"
  exit 0
fi

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
if git diff --cached --quiet; then
  echo "ไม่มีอะไรเปลี่ยน ไม่ commit"
  echo "changed=false" >> "${GITHUB_OUTPUT:-/dev/null}"
  exit 0
fi
git commit -q -m "$message"

# ถ้ามีคน push เข้ามาระหว่างที่งานรันอยู่ ให้ rebase แล้วลองใหม่
for attempt in 1 2 3; do
  if git push; then
    echo "changed=true" >> "${GITHUB_OUTPUT:-/dev/null}"
    exit 0
  fi
  echo "push ไม่สำเร็จ (ครั้งที่ $attempt) rebase แล้วลองใหม่"
  git pull --rebase --autostash
  sleep $((attempt * 5))
done
echo "push ไม่สำเร็จ" >&2
exit 1
