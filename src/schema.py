from __future__ import annotations

from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Topic(str, Enum):
    CLASSICAL_MECHANICS = "Classical Mechanics"
    ELECTROMAGNETISM = "Electromagnetism"
    THERMODYNAMICS = "Thermodynamics"
    OPTICS = "Optics"
    MODERN_PHYSICS = "Modern Physics"


class AnswerType(str, Enum):
    NUMERIC_WITH_UNIT = "numeric_with_unit"
    SYMBOLIC = "symbolic"
    DIMENSIONLESS = "dimensionless"


class ErrorCategory(str, Enum):
    UNIT_CONVERSION_ERROR = "unit_conversion_error"
    DIMENSIONAL_ERROR = "dimensional_error"
    SIGN_ERROR = "sign_error"
    TOLERANCE_ERROR = "tolerance_error"
    VALUE_MISMATCH = "value_mismatch"
    ALGEBRA_MISMATCH = "algebra_mismatch"
    SYMBOL_MISMATCH = "symbol_mismatch"
    UNIT_PARSE_ERROR = "unit_parse_error"
    FORMAT_ERROR = "format_error"


class BenchmarkTask(BaseModel):
    task_id: str
    topic: Topic
    prompt: str
    answer_type: AnswerType
    expected_value: Optional[float] = None
    expected_unit: Optional[str] = None
    expected_expr: Optional[str] = None
    variables: list[str] = Field(default_factory=list)
    rel_tol: float = Field(default=0.01, gt=0.0)
    abs_tol: float = Field(default=1e-9, ge=0.0)
    loose_rel_tol: float = Field(default=0.05, gt=0.0)
    trap_type: Optional[str] = None
    notes: Optional[str] = None


class ModelPrediction(BaseModel):
    task_id: str
    raw_output: str
    model_name: Optional[str] = None


class VerificationResult(BaseModel):
    task_id: str
    topic: str
    answer_type: str
    passed: bool
    error_category: Optional[ErrorCategory] = None
    parsed_value: Optional[float] = None
    parsed_unit: Optional[str] = None
    parsed_expr: Optional[str] = None
    converted_value: Optional[float] = None
    relative_error: Optional[float] = None
    method: Literal[
        "pint_exact",
        "dimensionless_numeric",
        "sympy_exact",
        "sympy_numeric_fallback",
        "failed_parse",
    ]
    details: str