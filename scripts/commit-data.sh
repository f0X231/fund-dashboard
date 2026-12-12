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

# ถ้า remote มี commit ที่งานนี้ไม่มี push จะถูก reject สาเหตุที่เจอจริง: run ที่รอคิว concurrency
# เริ่มจาก commit เก่า (github.sha ตอนถูกสั่ง) ขณะที่งานก่อนหน้า push ข้อมูลเข้าไปแล้ว
# (workflow ตอนนี้ checkout ref ล่าสุดแล้ว ส่วนนี้เป็นทางสำรอง)
# ไม่ใช้ git rebase เพราะ last_run.json จะ conflict ทุกครั้ง ให้สร้าง commit ใหม่บน remote ล่าสุดแทน:
#   - ไฟล์ข้อมูลที่งานนี้แก้: ใช้ของงานนี้ (daily กับ weekly เขียนคนละไฟล์กัน)
#   - ไฟล์ที่งานนี้ไม่ได้แก้: ใช้ของ remote
#   - last_run.json: merge ทีละ key ด้วย scraper.merge_meta (แต่ละงานเก็บ jobs/resume ของตัวเอง)
branch="$(git rev-parse --abbrev-ref HEAD)"
meta="data/meta/last_run.json"

replay_on_remote() {
  local ours tmp
  ours="$(git rev-parse HEAD)"
  tmp="$(mktemp -d)"
  git show "$ours^:$meta" > "$tmp/base.json" 2>/dev/null || echo '{}' > "$tmp/base.json"
  git show "$ours:$meta" > "$tmp/ours.json" 2>/dev/null || echo '{}' > "$tmp/ours.json"

  git fetch -q origin "$branch"
  git reset -q --hard "origin/$branch"

  # ไฟล์ใน data/ ที่ commit ของงานนี้แก้ (ไม่รวม last_run.json)
  git diff --name-only --no-renames -z "$ours^" "$ours" -- data ":(exclude)$meta" |
    while IFS= read -r -d '' f; do
      if git cat-file -e "$ours:$f" 2>/dev/null; then
        git checkout -q "$ours" -- "$f"
      else
        git rm -q --ignore-unmatch -- "$f"
      fi
    done

  cp "$meta" "$tmp/theirs.json" 2>/dev/null || echo '{}' > "$tmp/theirs.json"
  python3 -m scraper.merge_meta "$tmp/base.json" "$tmp/ours.json" "$tmp/theirs.json" "$meta"
  rm -rf "$tmp"

  git add -A data
  if git diff --cached --quiet; then
    echo "remote มีข้อมูลเดียวกันอยู่แล้ว ไม่ต้อง commit"
    return 1
  fi
  git commit -q -m "$message"
}

for attempt in 1 2 3 4 5; do
  if git push origin "HEAD:$branch"; then
    echo "changed=true" >> "${GITHUB_OUTPUT:-/dev/null}"
    exit 0
  fi
  echo "push ไม่สำเร็จ (ครั้งที่ $attempt) สร้าง commit ใหม่บน remote ล่าสุดแล้วลองใหม่"
  sleep $((attempt * 5))
  if ! replay_on_remote; then
    echo "changed=false" >> "${GITHUB_OUTPUT:-/dev/null}"
    exit 0
  fi
done
echo "push ไม่สำเร็จ" >&2
exit 1
