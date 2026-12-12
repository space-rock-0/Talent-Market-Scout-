from typing import List, Dict, Any


def render_ascii_workflow(steps: List[Dict[str, Any]]) -> str:
    lines = ["[START]"]
    for s in steps:
        lines.append(f"   |\n   v\n[Step {s.get('step')}: {s.get('tool')}]")
    lines.append("   |\n   v\n[END]")
    return "\n".join(lines)
