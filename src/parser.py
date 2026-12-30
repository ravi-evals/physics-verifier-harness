from __future__ import annotations

import ast
import re
from typing import Optional

import pint
import sympy as sp

# Single shared Pint registry
UREG = pint.UnitRegistry()
UREG.define("percent = 0.01 = %")

# Safe math functions allowed inside expressions
SAFE_FUNCTIONS: dict[str, sp.Basic | object] = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "exp": sp.exp,
    "log": sp.log,
    "ln": sp.log,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
}

# Safe mathematical constants
SAFE_CONSTANTS: dict[str, sp.Expr] = {
    "pi": sp.pi,
    "e": sp.E,
}

# Common unit aliases from LLM outputs -> Pint-friendly strings
UNIT_ALIASES: dict[str, str] = {
    "°C": "degC",
    "℃": "degC",
    "C": "degC",
    "celsius": "degC",
    "°F": "degF",
    "℉": "degF",
    "fahrenheit": "degF",
    "Ω": "ohm",
    "ohms": "ohm",
    "Ohms": "ohm",
    "μm": "micrometer",
    "µm": "micrometer",
    "μs": "microsecond",
    "µs": "microsecond",
    "μF": "microfarad",
    "µF": "microfarad",
    "μC": "microcoulomb",
    "µC": "microcoulomb",
    "J/kg·K": "J/(kg*K)",
    "m/s²": "m/s**2",
    "m/s^2": "m/s**2",
    "s^-1": "1/s",
    "m^-1": "1/m",
    "kg·m/s": "kg*m/s",
    "N·m": "N*m",
    "W/m²": "W/m**2",
    "W/m^2": "W/m**2",
    "J·s": "J*s",
}

_NUMBER_RE = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_FINAL_TAG_RE = re.compile(r"(?:final\s+answer|answer)\s*[:=]\s*(.+)", re.IGNORECASE)


class ParseError(ValueError):
    """Raised when an expression or answer string cannot be safely parsed."""


class UnitParseError(ValueError):
    """Raised when a unit string cannot be recognized by Pint."""


def clean_raw_output(text: str) -> str:
    """Strip wrappers, markdown fences, LaTeX delimiters, and extract final answer."""
    if not text or not text.strip():
        raise ParseError("Empty model output.")

    cleaned = text.strip()
    # Remove code fences
    cleaned = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", cleaned).strip()

    # If the model wrote "Final Answer: ...", take the last match
    matches = _FINAL_TAG_RE.findall(cleaned)
    if matches:
        cleaned = matches[-1].strip()

    # Remove surrounding $ or $$ delimiters
    cleaned = cleaned.strip("$").strip()
    # Drop trailing period if not part of a number
    if cleaned.endswith(".") and not re.search(r"\d\.$", cleaned):
        cleaned = cleaned[:-1].strip()

    # Strip left-hand side assignment like "F = 20 N" or "E = 1/2 * m * v**2"
    if "=" in cleaned and "==" not in cleaned:
        parts = cleaned.split("=")
        if len(parts) == 2 and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", parts[0].strip()):
            cleaned = parts[1].strip()

    # Normalize common unicode math symbols
    cleaned = (
        cleaned.replace("×", "*")
        .replace("·", "*")
        .replace("−", "-")
        .replace("–", "-")
        .replace("^", "**")
        .replace("\\pi", "pi")
        .replace("\\cdot", "*")
        .replace("\\times", "*")
    )

    # Python reserves 'lambda' as a keyword; map standalone lambda / \lambda to 'lam'
    cleaned = re.sub(r"\\lambda\b|\blambda\b", "lam", cleaned)

    # Convert simple \frac{a}{b} to ((a)/(b))
    frac_pattern = re.compile(r"\\frac\{([^{}]+)\}\{([^{}]+)\}")
    while frac_pattern.search(cleaned):
        cleaned = frac_pattern.sub(r"((\1)/(\2))", cleaned)

    # Convert simple \sqrt{a} to sqrt(a)
    cleaned = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", cleaned)

    if not cleaned:
        raise ParseError("Cleaned output is empty.")
    return cleaned


def _safe_eval_ast(node: ast.AST, allowed_vars: set[str]) -> sp.Expr:
    """Recursively convert an allow-listed AST into a SymPy expression."""
    if isinstance(node, ast.Expression):
        return _safe_eval_ast(node.body, allowed_vars)

    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return sp.Float(node.value) if isinstance(node.value, float) else sp.Integer(node.value)
        raise ParseError(f"Disallowed constant: {node.value!r}")

    if isinstance(node, ast.Name):
        name = node.id
        if name in SAFE_CONSTANTS:
            return SAFE_CONSTANTS[name]
        if name in allowed_vars:
            return sp.Symbol(name, real=True)
        # Allow unknown symbols to pass through so verifier can classify symbol_mismatch
        return sp.Symbol(name, real=True)

    if isinstance(node, ast.UnaryOp):
        operand = _safe_eval_ast(node.operand, allowed_vars)
        if isinstance(node.op, ast.UAdd):
            return operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ParseError(f"Disallowed unary operator: {type(node.op).__name__}")

    if isinstance(node, ast.BinOp):
        left = _safe_eval_ast(node.left, allowed_vars)
        right = _safe_eval_ast(node.right, allowed_vars)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            # Guard against absurd exponent DoS
            if isinstance(right, sp.Number) and abs(float(right)) > 100:
                raise ParseError(f"Exponent too large: {right}")
            return left ** right
        raise ParseError(f"Disallowed binary operator: {type(node.op).__name__}")

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ParseError("Only direct safe math function calls are allowed.")
        fn_name = node.func.id
        if fn_name not in SAFE_FUNCTIONS:
            raise ParseError(f"Disallowed function: {fn_name}")
        if node.keywords:
            raise ParseError("Keyword arguments are not allowed in expressions.")
        args = [_safe_eval_ast(arg, allowed_vars) for arg in node.args]
        return SAFE_FUNCTIONS[fn_name](*args)

    raise ParseError(f"Disallowed syntax node: {type(node).__name__}")


def parse_safe_expr(expr_str: str, allowed_vars: Optional[list[str]] = None) -> sp.Expr:
    """Safely parse a mathematical expression string into a SymPy expression."""
    cleaned = clean_raw_output(expr_str)
    # Reject suspicious characters or dunder access
    if "__" in cleaned or ";" in cleaned or "[" in cleaned or "]" in cleaned:
        raise ParseError(f"Unsafe characters detected in expression: {cleaned!r}")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise ParseError(f"Invalid math syntax: {cleaned!r}") from exc

    var_set = set(allowed_vars or [])
    return _safe_eval_ast(tree, var_set)


def normalize_unit_string(unit_str: str) -> str:
    """Normalize common LLM unit notations to Pint-compatible strings."""
    u = unit_str.strip()
    if u in UNIT_ALIASES:
        return UNIT_ALIASES[u]
    # Replace unicode superscripts/operators
    u = (
        u.replace("·", "*")
        .replace("×", "*")
        .replace("²", "**2")
        .replace("³", "**3")
        .replace("°", "deg")
        .replace("^", "**")
    )
    return u


def parse_quantity(raw_output: str) -> tuple[float, Optional[str]]:
    """Extract (numeric_value, unit_string_or_None) from raw model output."""
    cleaned = clean_raw_output(raw_output)
    match = re.match(rf"^({_NUMBER_RE})\s*(.*)$", cleaned)
    if not match:
        # Try parsing numeric expression like "3/2" or "sqrt(2)" without unit
        try:
            expr = parse_safe_expr(cleaned)
            if expr.free_symbols:
                raise ParseError(f"Expected numeric value, got symbolic expression: {cleaned!r}")
            return float(expr.evalf()), None
        except Exception as exc:
            raise ParseError(f"Could not extract numeric value from: {cleaned!r}") from exc

    val = float(match.group(1))
    unit_part = match.group(2).strip()
    if not unit_part:
        return val, None
    return val, normalize_unit_string(unit_part)


def to_pint_quantity(value: float, unit_str: str) -> pint.Quantity:
    """Create a Pint Quantity safely, raising UnitParseError on unknown units."""
    norm = normalize_unit_string(unit_str)
    try:
        unit = UREG.parse_units(norm)
        return UREG.Quantity(value, unit)
    except Exception as exc:
        raise UnitParseError(f"Unrecognized unit: {unit_str!r}") from exc