from __future__ import annotations

import math
from typing import Optional

import pint
import sympy as sp

from src.parser import (
    ParseError,
    UnitParseError,
    parse_quantity,
    parse_safe_expr,
    to_pint_quantity,
)
from src.schema import AnswerType, BenchmarkTask, ErrorCategory, VerificationResult

# Common metric scale factors used to detect unit_conversion_error when unit string is missing
_COMMON_SCALE_FACTORS = [1e-6, 1e-3, 1e-2, 1e2, 1e3, 1e6]


def _relative_error(actual: float, expected: float) -> float:
    if expected == 0.0:
        return abs(actual)
    return abs(actual - expected) / abs(expected)


def _is_close(actual: float, expected: float, rel_tol: float, abs_tol: float) -> bool:
    return math.isclose(actual, expected, rel_tol=rel_tol, abs_tol=abs_tol)


def _verify_numeric_with_unit(task: BenchmarkTask, raw_output: str) -> VerificationResult:
    assert task.expected_value is not None and task.expected_unit is not None
    try:
        val, unit_str = parse_quantity(raw_output)
    except ParseError as exc:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.FORMAT_ERROR,
            method="failed_parse",
            details=str(exc),
        )

    if unit_str is None:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.UNIT_PARSE_ERROR,
            parsed_value=val,
            method="failed_parse",
            details="Missing unit in answer; expected a physical quantity with units.",
        )

    try:
        pred_qty = to_pint_quantity(val, unit_str)
    except UnitParseError as exc:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.UNIT_PARSE_ERROR,
            parsed_value=val,
            parsed_unit=unit_str,
            method="failed_parse",
            details=str(exc),
        )

    exp_qty = to_pint_quantity(task.expected_value, task.expected_unit)

    # Check dimensional compatibility & convert
    try:
        converted_qty = pred_qty.to(exp_qty.units)
    except pint.DimensionalityError:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.DIMENSIONAL_ERROR,
            parsed_value=val,
            parsed_unit=unit_str,
            method="pint_exact",
            details=f"Incompatible dimensions: got {pred_qty.dimensionality}, expected {exp_qty.dimensionality}.",
        )

    conv_val = float(converted_qty.magnitude)
    rel_err = _relative_error(conv_val, task.expected_value)

    if _is_close(conv_val, task.expected_value, task.rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=True,
            parsed_value=val,
            parsed_unit=unit_str,
            converted_value=conv_val,
            relative_error=rel_err,
            method="pint_exact",
            details=f"Matched within rel_tol={task.rel_tol}.",
        )

    # Check sign flip (exact opposite magnitude)
    if task.expected_value != 0.0 and _is_close(-conv_val, task.expected_value, task.rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.SIGN_ERROR,
            parsed_value=val,
            parsed_unit=unit_str,
            converted_value=conv_val,
            relative_error=rel_err,
            method="pint_exact",
            details=f"Sign error: got {conv_val:.6g} {exp_qty.units}, expected {task.expected_value:.6g} {exp_qty.units}.",
        )

    # Check pure factor-of-10^k unit conversion slip (e.g., g vs kg, cm vs m)
    if task.expected_value != 0.0:
        for factor in _COMMON_SCALE_FACTORS:
            if _is_close(conv_val * factor, task.expected_value, task.rel_tol, task.abs_tol):
                return VerificationResult(
                    task_id=task.task_id,
                    topic=task.topic.value,
                    answer_type=task.answer_type.value,
                    passed=False,
                    error_category=ErrorCategory.UNIT_CONVERSION_ERROR,
                    parsed_value=val,
                    parsed_unit=unit_str,
                    converted_value=conv_val,
                    relative_error=rel_err,
                    method="pint_exact",
                    details=f"Off by scale factor ~{1/factor:g} (likely unit conversion error).",
                )

    # Check close tolerance miss (e.g., g=9.8 vs 9.81 or rounding)
    if _is_close(conv_val, task.expected_value, task.loose_rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.TOLERANCE_ERROR,
            parsed_value=val,
            parsed_unit=unit_str,
            converted_value=conv_val,
            relative_error=rel_err,
            method="pint_exact",
            details=f"Close but outside strict rel_tol={task.rel_tol} (rel_err={rel_err:.4f}).",
        )

    # Temperature offset trap (e.g., forgot +273.15 for Celsius <-> Kelvin)
    if str(exp_qty.units) in ("kelvin", "degree_Celsius"):
        if _is_close(abs(conv_val - task.expected_value), 273.15, 0.01, 0.5):
            return VerificationResult(
                task_id=task.task_id,
                topic=task.topic.value,
                answer_type=task.answer_type.value,
                passed=False,
                error_category=ErrorCategory.UNIT_CONVERSION_ERROR,
                parsed_value=val,
                parsed_unit=unit_str,
                converted_value=conv_val,
                relative_error=rel_err,
                method="pint_exact",
                details="Temperature scale offset error (~273.15 between Celsius and Kelvin).",
            )

    return VerificationResult(
        task_id=task.task_id,
        topic=task.topic.value,
        answer_type=task.answer_type.value,
        passed=False,
        error_category=ErrorCategory.VALUE_MISMATCH,
        parsed_value=val,
        parsed_unit=unit_str,
        converted_value=conv_val,
        relative_error=rel_err,
        method="pint_exact",
        details=f"Value mismatch: got {conv_val:.6g} {exp_qty.units}, expected {task.expected_value:.6g} {exp_qty.units}.",
    )


def _verify_dimensionless(task: BenchmarkTask, raw_output: str) -> VerificationResult:
    assert task.expected_value is not None
    try:
        val, unit_str = parse_quantity(raw_output)
    except ParseError as exc:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.FORMAT_ERROR,
            method="failed_parse",
            details=str(exc),
        )

    if unit_str is not None and unit_str not in ("%", "percent", "dimensionless", "rad"):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.DIMENSIONAL_ERROR,
            parsed_value=val,
            parsed_unit=unit_str,
            method="dimensionless_numeric",
            details=f"Expected dimensionless quantity, got unit {unit_str!r}.",
        )

    if unit_str in ("%", "percent"):
        val = val / 100.0

    rel_err = _relative_error(val, task.expected_value)
    if _is_close(val, task.expected_value, task.rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=True,
            parsed_value=val,
            converted_value=val,
            relative_error=rel_err,
            method="dimensionless_numeric",
            details="Matched dimensionless value within tolerance.",
        )

    if task.expected_value != 0.0 and _is_close(-val, task.expected_value, task.rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.SIGN_ERROR,
            parsed_value=val,
            converted_value=val,
            relative_error=rel_err,
            method="dimensionless_numeric",
            details="Sign error on dimensionless value.",
        )

    if _is_close(val, task.expected_value, task.loose_rel_tol, task.abs_tol):
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.TOLERANCE_ERROR,
            parsed_value=val,
            converted_value=val,
            relative_error=rel_err,
            method="dimensionless_numeric",
            details=f"Close but outside rel_tol={task.rel_tol}.",
        )

    return VerificationResult(
        task_id=task.task_id,
        topic=task.topic.value,
        answer_type=task.answer_type.value,
        passed=False,
        error_category=ErrorCategory.VALUE_MISMATCH,
        parsed_value=val,
        converted_value=val,
        relative_error=rel_err,
        method="dimensionless_numeric",
        details=f"Got {val:.6g}, expected {task.expected_value:.6g}.",
    )


def _deterministic_numeric_equiv(
    pred_expr: sp.Expr,
    exp_expr: sp.Expr,
    variables: list[str],
    rel_tol: float,
) -> Optional[bool]:
    """Deterministic multi-point substitution fallback (no randomness)."""
    # Fixed positive non-degenerate test points to avoid poles/symmetry traps
    point_sets = [
        [1.3, 2.7, 3.1, 4.3, 5.9, 6.1],
        [0.7, 1.9, 2.3, 3.7, 4.1, 5.3],
        [2.1, 3.3, 4.7, 5.1, 6.7, 7.3],
    ]
    syms = [sp.Symbol(v, real=True) for v in variables]
    matches = 0
    valid_points = 0
    for pts in point_sets:
        subs_map = {s: pts[i % len(pts)] + 0.13 * i for i, s in enumerate(syms)}
        try:
            pv = complex(pred_expr.subs(subs_map).evalf())
            ev = complex(exp_expr.subs(subs_map).evalf())
            if not (math.isfinite(pv.real) and math.isfinite(ev.real)):
                continue
            if abs(pv.imag) > 1e-6 or abs(ev.imag) > 1e-6:
                continue
            valid_points += 1
            if math.isclose(pv.real, ev.real, rel_tol=rel_tol, abs_tol=1e-9):
                matches += 1
        except Exception:
            continue
    if valid_points == 0:
        return None
    return matches == valid_points


def _verify_symbolic(task: BenchmarkTask, raw_output: str) -> VerificationResult:
    assert task.expected_expr is not None
    try:
        pred_expr = parse_safe_expr(raw_output, task.variables)
    except ParseError as exc:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.FORMAT_ERROR,
            method="failed_parse",
            details=str(exc),
        )

    exp_expr = parse_safe_expr(task.expected_expr, task.variables)
    pred_syms = {str(s) for s in pred_expr.free_symbols}
    exp_syms = {str(s) for s in exp_expr.free_symbols}

    if pred_syms != exp_syms:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=False,
            error_category=ErrorCategory.SYMBOL_MISMATCH,
            parsed_expr=str(pred_expr),
            method="sympy_exact",
            details=f"Symbol mismatch: got {sorted(pred_syms)}, expected {sorted(exp_syms)}.",
        )

    # 1. Exact SymPy symbolic check
    try:
        diff = sp.simplify(pred_expr - exp_expr)
        if diff == 0:
            return VerificationResult(
                task_id=task.task_id,
                topic=task.topic.value,
                answer_type=task.answer_type.value,
                passed=True,
                parsed_expr=str(pred_expr),
                method="sympy_exact",
                details="Exact symbolic equivalence confirmed by SymPy.",
            )
        if sp.simplify(pred_expr + exp_expr) == 0:
            return VerificationResult(
                task_id=task.task_id,
                topic=task.topic.value,
                answer_type=task.answer_type.value,
                passed=False,
                error_category=ErrorCategory.SIGN_ERROR,
                parsed_expr=str(pred_expr),
                method="sympy_exact",
                details="Symbolic expression is the exact negative of the expected answer.",
            )
    except Exception:
        pass

    # 2. Deterministic numeric fallback
    fallback = _deterministic_numeric_equiv(pred_expr, exp_expr, sorted(exp_syms), rel_tol=1e-6)
    if fallback is True:
        return VerificationResult(
            task_id=task.task_id,
            topic=task.topic.value,
            answer_type=task.answer_type.value,
            passed=True,
            parsed_expr=str(pred_expr),
            method="sympy_numeric_fallback",
            details="Equivalent across deterministic multi-point numeric evaluation.",
        )

    return VerificationResult(
        task_id=task.task_id,
        topic=task.topic.value,
        answer_type=task.answer_type.value,
        passed=False,
        error_category=ErrorCategory.ALGEBRA_MISMATCH,
        parsed_expr=str(pred_expr),
        method="sympy_numeric_fallback",
        details=f"Not equivalent: got {pred_expr}, expected {exp_expr}.",
    )


def verify_answer(task: BenchmarkTask, raw_output: str) -> VerificationResult:
    """Main entry point: deterministically verify an LLM answer against a task."""
    if task.answer_type == AnswerType.NUMERIC_WITH_UNIT:
        return _verify_numeric_with_unit(task, raw_output)
    if task.answer_type == AnswerType.DIMENSIONLESS:
        return _verify_dimensionless(task, raw_output)
    if task.answer_type == AnswerType.SYMBOLIC:
        return _verify_symbolic(task, raw_output)
    return VerificationResult(
        task_id=task.task_id,
        topic=task.topic.value,
        answer_type=str(task.answer_type),
        passed=False,
        error_category=ErrorCategory.FORMAT_ERROR,
        method="failed_parse",
        details=f"Unsupported answer_type: {task.answer_type}",
    )