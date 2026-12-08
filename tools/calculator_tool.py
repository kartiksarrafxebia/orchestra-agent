
import ast
import math
import operator
from typing import Annotated, Literal

from langchain_core.tools import tool


def fmt(value: float) -> str:
    """58.0 -> '58', 1/3 -> '0.3333333333' (10 significant decimals, no float noise like 0.30000000000000004)."""
    if float(value).is_integer() and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.10g}"


Operation = Literal["add", "subtract", "multiply", "divide", "modulus", "power", "square_root", "percentage"]


@tool
def calculate(
    # Optional on purpose: Groq rejects a whole request when a model leaves out a *required* argument;
    # optional lets the tool reply with an error the model can correct instead.
    operation: Annotated[Operation | None, "Which operation to perform (always give this)"] = None,
    a: Annotated[float | None, "First number (for percentage: the percent, e.g. 15 for 15%)"] = None,
    b: Annotated[float | None, "Second number; leave out for square_root (for percentage: the total)"] = None,
) -> str:
    """Perform ONE arithmetic operation on one or two numbers. Always pass `operation` and `a`.
    For expressions with several steps, call this once per step, following BODMAS/PEMDAS."""

    operations = {
        "add": lambda: a + b,
        "subtract": lambda: a - b,
        "multiply": lambda: a * b,
        "divide": lambda: a / b,
        "modulus": lambda: a % b,
        "power": lambda: a ** b,
        "square_root": lambda: math.sqrt(a),
        "percentage": lambda: (a / 100) * b
    }

    if operation not in operations:
        return ("Error: give `operation`, one of: " + ", ".join(operations) +
                ". For an average use calculate_average; for a whole expression use evaluate_expression.")

    if a is None:
        return "Error: give the first number `a`."

    if operation in ("add", "subtract", "multiply",
                     "divide", "modulus", "power",
                     "percentage") and b is None:
        return "Error: Second number is required."

    if not math.isfinite(a) or (
        b is not None and not math.isfinite(b)
    ):
        return "Error: Invalid numeric input."

    if operation in ("divide", "modulus") and b == 0:
        return "Error: Division by zero is undefined."

    if operation == "square_root" and a < 0:
        return "Error: Negative square root is unsupported."

    try:
        result = operations[operation]()

        if isinstance(result, complex) or not math.isfinite(result):
            return "Error: Result is outside supported numeric range."

        return fmt(result)

    except (OverflowError, ValueError, ZeroDivisionError):
        return "Error: Unable to perform calculation."


_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node: ast.AST) -> float:
    """Evaluate an arithmetic syntax tree: numbers, + - * / % **, unary +/- and brackets only.
    Never calls eval(), so names, function calls and attribute access are rejected."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("exponent too large")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("only numbers, + - * / % ** and brackets are allowed")


@tool
def evaluate_expression(
    expression: Annotated[str, "Arithmetic expression, e.g. '(12 + 8) * 3' or '2 ** 10 / 4'"],
) -> str:
    """Evaluate a whole arithmetic expression with correct BODMAS/PEMDAS order in one step.
    Supports numbers, + - * / % ** (power) and brackets. Use x or × for multiply only as *."""
    text = expression.replace("×", "*").replace("÷", "/").replace("^", "**").strip()
    if not text or len(text) > 200:
        return "Error: Provide an expression of 1 to 200 characters."
    try:
        result = _eval_node(ast.parse(text, mode="eval").body)
    except ZeroDivisionError:
        return "Error: Division by zero is undefined."
    except (SyntaxError, ValueError, OverflowError, TypeError) as e:
        return f"Error: Invalid expression ({e})."
    if isinstance(result, complex) or not math.isfinite(result):
        return "Error: Result is outside supported numeric range."
    return fmt(result)


@tool
def calculate_average(numbers: list[float]) -> str:
    """Calculate the average of a list of numbers."""

    if not numbers or len(numbers) > 100:
        return "Error: Provide between 1 and 100 numbers."

    if any(not math.isfinite(n) for n in numbers):
        return "Error: Invalid numeric input."

    return fmt(sum(numbers) / len(numbers))
