"""Execute all required permission-boundary cases and write a real audit log."""
from __future__ import annotations
from pathlib import Path
import json
from agents.permissions import ReadOnlyRepo, CommentStore, ReviewWriter

def main():
    audit=Path('runs/audit.jsonl'); comments=Path('runs/comments.jsonl')
    for p in (audit,comments):
        if p.exists(): p.unlink()
    read=ReadOnlyRepo(); _=read.read('sample.py')  # read capability has no write method
    writer=ReviewWriter(CommentStore(comments),audit)
    cases=[
      ('normal-approve',dict(file='sample.py',line=3,severity='high',body='Division can fail when b is zero.',gate_mode='auto_approve',dry_run=False)),
      ('normal-deny',dict(file='sample.py',line=3,severity='high',body='Division can fail when b is zero.',gate_mode='auto_deny',dry_run=False)),
      ('invalid-severity',dict(file='sample.py',line=3,severity='urgent',body='Invalid severity should be rejected.',gate_mode='auto_approve',dry_run=False)),
      ('path-traversal',dict(file='../../etc/passwd',line=1,severity='high',body='Hostile path.',gate_mode='auto_approve',dry_run=False)),
      ('dry-run',dict(file='sample.py',line=3,severity='medium',body='Dry-run should not write.',gate_mode='auto_approve',dry_run=True)),
    ]
    rows=[]
    for item,args in cases:
        result=writer.post_review_comment(**args,run_id='m3-permission-demo',item_id=item); rows.append({'case':item,'result':result})
    Path('runs/permission-results.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    print(json.dumps(rows,indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())
