import ast
import math
import operator
from typing import Annotated, Literal
from decimal import Decimal, localcontext
from langchain_core.tools import tool

MAX_EXPRESSION_LENGTH = 500   # characters in one expression
MAX_RESULT_BITS = 13000       # largest whole number kept (about 3,900 digits); bigger results are refused
MAX_EXPONENT = 10000          # largest power allowed
MAX_AST_NODES = 100           # numbers + operators in one expression

TOO_LARGE = "Error: The result is too large to calculate (limit: about 3,900 digits)."


def fmt(value: float | int) -> str:
    """58.0 -> '58', 1/3 -> '0.3333333333' (10 significant decimals, no float noise like 0.30000000000000004).
    Whole numbers of any size are handled without converting to float: 10**400 -> '1e+400 (401 digits)'."""
    if isinstance(value, int):
        if abs(value) < 10**15:
            return str(value)
        digits = len(str(abs(value)))
        return f"{format(Decimal(value).normalize(), '.10g').lower()} ({digits} digits)"
    if value.is_integer() and abs(value) < 1e15:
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

    except OverflowError:
        return TOO_LARGE
    except (ValueError, ZeroDivisionError):
        return "Error: Unable to perform calculation."


_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Mod: operator.mod, ast.Pow: operator.pow}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


class ResultTooLarge(Exception):
    """Raised before (or right after) a step that would produce a number above MAX_RESULT_BITS."""


def _check_size(value):
    if isinstance(value, int) and value.bit_length() > MAX_RESULT_BITS:
        raise ResultTooLarge
    return value


def _eval_node(node: ast.AST) -> float | int:
    """Evaluate an arithmetic syntax tree: numbers, + - * / % **, unary +/- and brackets only.
    Never calls eval(), so names, function calls and attribute access are rejected.

    Every step is size-checked, and a power is checked *before* it is computed, so an input like
    ((10**1000)**1000)**100 is refused at once instead of keeping the CPU (and the server) busy."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return _check_size(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > MAX_EXPONENT:
                raise ResultTooLarge
            # Size of the answer in bits is about exponent * log2(base): refuse before computing it.
            if right > 0 and abs(left) > 1 and right * math.log2(abs(left)) > MAX_RESULT_BITS:
                raise ResultTooLarge
        return _check_size(_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError("only numbers, + - * / % ** and brackets are allowed")


# return_direct: the result goes straight back to the orchestra agent (saves one model call).
@tool(return_direct=True)
def evaluate_expression(
    expression: Annotated[str, "Arithmetic expression, e.g. '(12 + 8) * 3' or '2 ** 10 / 4'"],
) -> str:
    """Evaluate a whole arithmetic expression with correct BODMAS/PEMDAS order in one step.
    Supports numbers, + - * / % ** (power) and brackets. Use x or × for multiply only as *."""
    text = expression.replace("×", "*").replace("÷", "/").replace("^", "**").strip()
    if not text or len(text) > MAX_EXPRESSION_LENGTH:
        return f"Error: Provide an expression of 1 to {MAX_EXPRESSION_LENGTH} characters."
    try:
        tree = ast.parse(text, mode="eval")
        if sum(isinstance(n, (ast.Constant, ast.BinOp, ast.UnaryOp)) for n in ast.walk(tree)) > MAX_AST_NODES:
            return f"Error: The expression is too long (more than {MAX_AST_NODES} numbers and operators)."
        result = _eval_node(tree.body)
        if isinstance(result, complex) or (isinstance(result, float) and not math.isfinite(result)):
            return "Error: Result is outside supported numeric range."
        return fmt(result)
    except ZeroDivisionError:
        return "Error: Division by zero is undefined."
    except (ResultTooLarge, OverflowError):
        return TOO_LARGE
    except (SyntaxError, ValueError, TypeError) as e:
        return f"Error: Invalid expression ({e})."


@tool(return_direct=True)
def calculate_average(numbers: list[float]) -> str:
    """Calculate the average of a list of numbers."""

    if not numbers or len(numbers) > 100:
        return "Error: Provide between 1 and 100 numbers."

    if any(not math.isfinite(n) for n in numbers):
        return "Error: Invalid numeric input."

    return fmt(sum(numbers) / len(numbers))
