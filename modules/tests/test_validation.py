from modules.validation import *

def test_require_number():
    assert require_number(["1","2","3"]) == [1,2,3]

assert require_number(["1", "2", "3"]) == [1, 2, 3]
assert require_number(-1, False, True) == -1
assert validate_number(None, True, True) == (False, "Not a number, type <class 'NoneType'>")
assert require_number("10") == 10
assert require_number("-5", False, True) == -5
assert validate_number(True) == (False, "Not a number, type <class 'bool'>")
assert validate_number(float("inf")) == (False, "Not a finite number")
assert require_number([1, "2", 3]) == [1, 2, 3]
assert validate_number(float("nan")) == (False, 'Not a finite number')
assert require_number(0, True) == 0
assert require_number("0", True) == 0

try:
    require_number([1, "yes", 3])
except ValueError:
    pass  # Expected behaviour
else:
    raise AssertionError("Expected ValueError")

try:
    require_number("-5", False, False)
except ValueError:
    pass  # Expected behaviour
else:
    raise AssertionError("Expected ValueError")

try:
    require_number(0)
except ValueError:
    pass  # Expected behaviour
else:
    raise AssertionError("Expected ValueError")