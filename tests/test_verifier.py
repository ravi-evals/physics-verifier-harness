import pytest

from src.parser import ParseError, parse_safe_expr
from src.schema import AnswerType, BenchmarkTask, ErrorCategory, Topic
from src.verifier import verify_answer


def _num_task(
    value: float,
    unit: str,
    rel_tol: float = 0.01,
    loose_rel_tol: float = 0.05,
) -> BenchmarkTask:
    return BenchmarkTask(
        task_id="TEST-NUM",
        topic=Topic.CLASSICAL_MECHANICS,
        prompt="Test numeric task",
        answer_type=AnswerType.NUMERIC_WITH_UNIT,
        expected_value=value,
        expected_unit=unit,
        rel_tol=rel_tol,
        loose_rel_tol=loose_rel_tol,
    )


def _sym_task(expr: str, variables: list[str]) -> BenchmarkTask:
    return BenchmarkTask(
        task_id="TEST-SYM",
        topic=Topic.CLASSICAL_MECHANICS,
        prompt="Test symbolic task",
        answer_type=AnswerType.SYMBOLIC,
        expected_expr=expr,
        variables=variables,
    )


def test_unit_conversion_pass():
    task = _num_task(10.0, "J")
    res = verify_answer(task, "0.01 kJ")
    assert res.passed is True
    assert res.method == "pint_exact"
    assert res.error_category is None


def test_latex_wrapper_and_final_answer_prefix():
    task = _num_task(4.0, "J")
    res = verify_answer(task, "Work done = 4 J.\nFinal Answer: $4.0 J$")
    assert res.passed is True


def test_temperature_celsius_to_kelvin_pass():
    task = _num_task(300.15, "K", rel_tol=0.005)
    res = verify_answer(task, "27 °C")
    assert res.passed is True


def test_temperature_offset_trap_unit_conversion_error():
    task = _num_task(300.15, "K", rel_tol=0.005, loose_rel_tol=0.02)
    res = verify_answer(task, "27 K")
    assert res.passed is False
    assert res.error_category == ErrorCategory.UNIT_CONVERSION_ERROR


def test_factor_of_1000_unit_conversion_error():
    task = _num_task(4.0, "J")
    res = verify_answer(task, "4000 J")
    assert res.passed is False
    assert res.error_category == ErrorCategory.UNIT_CONVERSION_ERROR


def test_dimensional_error():
    task = _num_task(10.0, "J")
    res = verify_answer(task, "10 N")
    assert res.passed is False
    assert res.error_category == ErrorCategory.DIMENSIONAL_ERROR


def test_sign_error_numeric():
    task = _num_task(-5.0, "m/s**2")
    res = verify_answer(task, "5.0 m/s^2")
    assert res.passed is False
    assert res.error_category == ErrorCategory.SIGN_ERROR


def test_tolerance_error():
    task = _num_task(98.1, "J", rel_tol=0.005, loose_rel_tol=0.05)
    # ~2% off: outside strict 0.5%, inside loose 5%
    res = verify_answer(task, "100.0 J")
    assert res.passed is False
    assert res.error_category == ErrorCategory.TOLERANCE_ERROR


def test_value_mismatch():
    task = _num_task(30.0, "J")
    res = verify_answer(task, "12.0 J")
    assert res.passed is False
    assert res.error_category == ErrorCategory.VALUE_MISMATCH


def test_unit_parse_error_missing_unit():
    task = _num_task(4.0, "J")
    res = verify_answer(task, "4.0")
    assert res.passed is False
    assert res.error_category == ErrorCategory.UNIT_PARSE_ERROR


def test_unit_parse_error_unknown_unit():
    task = _num_task(4.0, "J")
    res = verify_answer(task, "4.0 bananas")
    assert res.passed is False
    assert res.error_category == ErrorCategory.UNIT_PARSE_ERROR


def test_format_error_garbage_output():
    task = _num_task(4.0, "J")
    res = verify_answer(task, "I cannot solve this problem.")
    assert res.passed is False
    assert res.error_category == ErrorCategory.FORMAT_ERROR


def test_dimensionless_percent_conversion():
    task = BenchmarkTask(
        task_id="TD-DIM",
        topic=Topic.THERMODYNAMICS,
        prompt="Carnot efficiency",
        answer_type=AnswerType.DIMENSIONLESS,
        expected_value=0.5,
        rel_tol=0.01,
    )
    assert verify_answer(task, "50 %").passed is True
    assert verify_answer(task, "0.5").passed is True


def test_symbolic_equivalent_forms():
    ke_task = _sym_task("0.5*m*v**2", ["m", "v"])
    assert verify_answer(ke_task, "(m*v^2)/2").passed is True
    assert verify_answer(ke_task, "1/2 * m * v * v").passed is True

    parallel_task = _sym_task("(R1*R2)/(R1+R2)", ["R1", "R2"])
    assert verify_answer(parallel_task, "1/(1/R1 + 1/R2)").passed is True


def test_symbolic_sign_error():
    task = _sym_task("1 - Tc/Th", ["Th", "Tc"])
    res = verify_answer(task, "Tc/Th - 1")
    assert res.passed is False
    assert res.error_category == ErrorCategory.SIGN_ERROR


def test_symbolic_symbol_mismatch():
    task = _sym_task("L_wave*D/d", ["L_wave", "D", "d"])
    res = verify_answer(task, "lambda*D/d")
    assert res.passed is False
    assert res.error_category == ErrorCategory.SYMBOL_MISMATCH


def test_symbolic_algebra_mismatch():
    task = _sym_task("0.5*m*v**2", ["m", "v"])
    res = verify_answer(task, "m*v**2")
    assert res.passed is False
    assert res.error_category == ErrorCategory.ALGEBRA_MISMATCH


@pytest.mark.parametrize(
    "malicious_input",
    [
        "__import__('os').system('echo pwned')",
        "eval('1+1')",
        "open('secret.txt').read()",
        "10**10000",
        "a[0]",
    ],
)
def test_parser_blocks_unsafe_expressions(malicious_input: str):
    with pytest.raises(ParseError):
        parse_safe_expr(malicious_input, ["a"])