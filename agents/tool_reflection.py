"""Composition choice for Lab 3.1: Ordering A — tools in generation.

The tool agent grounds the first draft; the existing reflection evaluator sees
only the draft. This choice targets better first drafts and fewer reflection
iterations while keeping the evaluator's immutable-task discipline intact.
"""
from __future__ import annotations
from agents.tool_agent import ToolAgent
from agents.live_reflection_backend import AnthropicReflectionBackend

class ToolGroundedReflectionBackend(AnthropicReflectionBackend):
    def __init__(self, *, log_dir="runs/tools"):
        super().__init__(); self.tool_agent=ToolAgent(log_dir=log_dir)
    def generate(self, task_statement: str, task_input: str):
        prompt=f"""{task_statement}\n\nUse read-only tools when they can establish concrete evidence. Return the final review as JSON.\n\nCode:\n```python\n{task_input}\n```"""
        result=self.tool_agent.run(prompt,item_id="reflection-generation")
        # Reflection expects a usage-shaped object; preserve measured token counts.
        class U:
            input_tokens=result.get('input_tokens',0); output_tokens=result.get('output_tokens',0)
            cache_creation_input_tokens=0; cache_read_input_tokens=0; cost_usd=0.0; latency_ms=0.0
        return result['text'], U()
