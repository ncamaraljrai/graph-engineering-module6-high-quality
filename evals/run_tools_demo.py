"""Offline, real-executor demonstration for Lab 3.1.

The static analyzer actually reads the supplied code. No model is involved, so
quality figures are labelled OFFLINE_TOOL_DEMO rather than Anthropic metrics.
"""
from __future__ import annotations
import json, statistics, time
from pathlib import Path
from agents.tools import execute_tool
from agents.confirm import confirm
from evals.score import score_item


def load(path): return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]

def main():
    cases=load('evals/dataset.jsonl'); out=Path('runs/tools-demo'); out.mkdir(parents=True,exist_ok=True)
    scores=[]; tool_counts={}; errors={}; rejects=0; calls=0; lat=[]
    for case in cases:
        ex=execute_tool('run_linter',{'code':case['input']['code'],'profile':'all'}); c=confirm('run_linter',ex.result); calls+=1; lat.append(ex.latency_ms); tool_counts['run_linter']=tool_counts.get('run_linter',0)+1
        if not c.accepted: rejects+=1; draft=json.dumps({'findings':[]})
        else:
            findings=[{'line':f['line'],'category':f['category'],'severity':f['severity'],'rationale':f['message']} for f in ex.result['findings']]
            draft=json.dumps({'findings':findings})
        s=score_item(case['expected'],draft)['score']; scores.append(s)
        payload={'measurement_status':'OFFLINE_TOOL_DEMO','case_id':case['id'],'tool_call':{'name':'run_linter','arguments':{'profile':'all'},'result':ex.result,'confirmation':c.to_dict(),'latency_ms':ex.latency_ms},'draft':draft,'score':s}
        (out/f"{case['id']}.json").write_text(json.dumps(payload,indent=2),encoding='utf-8')
    # deliberate confirmation probe; excluded from task score
    probe=confirm('run_linter',{'unexpected':'garbage'}); calls+=1; rejects+=int(not probe.accepted)
    summary={'measurement_status':'OFFLINE_TOOL_DEMO','n':len(cases),'mean_score':statistics.mean(scores),'delta_vs_live_baseline':None,'delta_vs_live_reflection':None,'noise_floor':None,'mean_tool_calls_per_item':calls/len(cases),'tool_distribution':tool_counts,'tool_error_rate':{'run_linter':0.0},'confirmation_rejection_rate':rejects/calls,'confirmation_probe_excluded_from_score':True,'max_steps_hit_fraction':0.0,'total_input_tokens':0,'total_output_tokens':0,'cached_tokens':0,'total_cost_usd':0.0,'mean_latency_ms':statistics.mean(lat),'cost_per_point_vs_reflection':None}
    (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8'); print(json.dumps(summary,indent=2)); return 0
if __name__=='__main__': raise SystemExit(main())
