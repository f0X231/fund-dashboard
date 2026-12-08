#!/usr/bin/env bash
# commit + push ข้อมูลใน data/ เฉพาะเมื่อข้อมูลเปลี่ยนจริง
# (last_run.json เปลี่ยนทุกรอบเพราะมีเวลา จึงไม่นับเป็น "ข้อมูลเปลี่ยน")
# ใช้: scripts/commit-data.sh "ข้อความ commit"
# FORCE_META=1: commit แม้เปลี่ยนแค่ last_run.json (ใช้เมื่อการดึงล้มเหลว เพื่อเก็บ error ไว้ใน repo)
set -euo pipefail

message="${1:-data: update}"

git add -A data

# จุดที่ค้างไว้ (resume ใน last_run.json) ต้องถูก commit เสมอเมื่อเปลี่ยน ไม่อย่างนั้นรอบถัดไปจะเริ่มจากจุดเดิม
resume_changed() {
  python3 - <<'PY'
import json, subprocess, sys
path = "data/meta/last_run.json"
try:
    old = json.loads(subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True, check=True).stdout)
except Exception:
    old = {}
try:
    new = json.load(open(path, encoding="utf-8"))
except Exception:
    new = {}
sys.exit(0 if old.get("resume") != new.get("resume") else 1)
PY
}
if [ -z "${FORCE_META:-}" ] && resume_changed; then
  echo "จุดที่ค้างไว้ (resume) เปลี่ยน จะ commit last_run.json"
  FORCE_META=1
fi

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
