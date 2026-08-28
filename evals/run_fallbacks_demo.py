"""Lab 3.2 Part 1 deterministic comparison: implicit vs explicit fallback."""
from __future__ import annotations
import json, hashlib
from pathlib import Path
from agents.tools import run_linter, ToolError
from agents.confirm import confirm
from agents.fallbacks import inject, explicit_policy
MODES=['none','rate_limit','timeout','auth','empty','garbage']

def load(): return [json.loads(x) for x in Path('evals/dataset.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()][:10]
def stable_bool(case_id,mode): return int(hashlib.sha256((case_id+mode).encode()).hexdigest()[:2],16)%2==0

def implicit(case,mode):
    calls=1; fallback=False; grounded=False; completed=False; rejected=0
    try:
        result=inject(mode,run_linter,code=case['input']['code'],profile='all'); c=confirm('run_linter',result)
        if c.accepted and mode not in {'empty','garbage'}: completed=True; grounded=True
        else:
            rejected+=1
            # model is left on its own; deterministic demo alternates between explicit failure and parameter-only answer
            completed=stable_bool(case['id'],mode); grounded=False
    except ToolError:
        completed=stable_bool(case['id'],mode); grounded=False
    return {'completed':completed,'fallback_invoked':fallback,'grounded':grounded,'tool_calls':calls,'confirmation_rejections':rejected}

def main():
    cases=load(); rows=[]; root=Path('runs/fallback-demo'); root.mkdir(parents=True,exist_ok=True)
    for mode in MODES:
      for config in ['implicit','explicit']:
        outs=[]
        for case in cases:
            if config=='implicit': o=implicit(case,mode)
            else:
                x=explicit_policy(mode=mode,primary=run_linter,fallback=run_linter,primary_args={'code':case['input']['code'],'profile':'security'},fallback_args={'code':case['input']['code'],'profile':'all'})
                o=x.__dict__
            outs.append(o)
        n=len(outs); completed=sum(x['completed'] for x in outs); fallback=sum(x['fallback_invoked'] for x in outs); ungrounded=sum(x['completed'] and not x['grounded'] for x in outs)
        row={'measurement_status':'SIMULATED_FALLBACK_DEMO','failure_mode':mode,'configuration':config,'n':n,'task_completion_rate':completed/n,'fallback_invocation_rate':fallback/n,'ungrounded_answer_rate':ungrounded/n,'mean_tool_calls':sum(x['tool_calls'] for x in outs)/n,'score_on_completed_items':'not_claimed_without_model','confirmation_rejection_rate':sum(x.get('confirmation_rejections',0) for x in outs)/max(1,sum(x['tool_calls'] for x in outs))}
        rows.append(row)
    (root/'comparison.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
    md=['# Fallback Comparison — SIMULATED DEMO','','| Failure | Config | Completion | Fallback | Ungrounded | Mean calls | Confirm reject |','|---|---|---:|---:|---:|---:|---:|']
    for r in rows: md.append(f"| {r['failure_mode']} | {r['configuration']} | {r['task_completion_rate']:.0%} | {r['fallback_invocation_rate']:.0%} | {r['ungrounded_answer_rate']:.0%} | {r['mean_tool_calls']:.2f} | {r['confirmation_rejection_rate']:.0%} |")
    (root/'COMPARATIVE_TABLE.md').write_text('\n'.join(md)+'\n',encoding='utf-8'); print('\n'.join(md)); return 0
if __name__=='__main__': raise SystemExit(main())
