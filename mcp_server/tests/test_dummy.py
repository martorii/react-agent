import pytest


# The functions we are testing (usually these would be in a separate file)
def add(a, b):
    return a + b


def divide(a, b):
    if b == 0:
        raise ValueError("Cannot divide by zero")
    return a / b


# --- Simple Assertions ---


def test_add_positive_numbers():
    assert add(2, 3) == 5


def test_add_strings():
    assert add("hello ", "world") == "hello world"


# --- Testing for Exceptions ---


def test_divide_by_zero():
    with pytest.raises(ValueError, match="Cannot divide by zero"):
        divide(10, 0)


# --- Using Parametrize (Run the same test with different data) ---


@pytest.mark.parametrize(
    "input_a, input_b, expected",
    [
        (1, 1, 2),
        (10, 20, 30),
        (0.1, 0.2, 0.3),  # Note: This might fail due to float precision!
    ],
)
def test_add_multiple_variants(input_a, input_b, expected):
    # Using pytest.approx for floating point comparisons
    assert add(input_a, input_b) == pytest.approx(expected)
