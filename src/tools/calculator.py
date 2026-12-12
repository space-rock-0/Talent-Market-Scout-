import ast
import operator as op
from typing import Any
from src.tools.base_tool import BaseTool

OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv}


def _eval_expr(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval_expr(node.left), _eval_expr(node.right))
    raise ValueError("Unsupported expression")


class CalculatorTool(BaseTool):
    name = "calculator"
    description = "Safely evaluates deterministic arithmetic expressions."

    async def execute(self, input_data: Any) -> str:
        try:
            tree = ast.parse(str(input_data), mode="eval")
            return str(_eval_expr(tree.body))
        except Exception as exc:
            return f"Calculation error: {exc}"
