import numpy as np

def validate_number(value, allow_zero=False,negative=False,allow_none=False):
    if value is None and allow_none:
        return True, None
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        try:
            if isinstance(value,bool):
                return False, f"Not a number, type {value.__class__}"
            value = float(value)
        except (ValueError, TypeError):
            return False, f"Not a number, type {value.__class__}"
    if np.isnan(value) or np.isinf(value):
        return False, "Not a finite number"
    if (value < 0 and not negative) or (value == 0 and not allow_zero):
        return False, "Must be positive"
    return True, value

def require_number(x,allow_zero=False,negative=False):
    if isinstance(x,list):
        nums = []
        for number in x:
            a,_ = validate_number(number,allow_zero,negative)
            if not a:
                raise ValueError(f"{number}, {_}")
            else:
                nums.append(_)
        return nums
    else:
        a, _ = validate_number(x, allow_zero,negative)
        if not a:
            raise ValueError(f"{x}, {_}")
        return _

def validate_list(x,allow_zero=False,negative=False,allow_none=False):
    if isinstance(x,list):
        nums = []
        for number in x:
            a, _ = validate_number(number, allow_zero, negative,allow_none)
            if not a:
                return a, _
            else:
                nums.append(_)
        return True, nums
    return False, None

def sigmoid(x):
    x = require_number(x,False,False)
    return 1 / (1+np.e**(np.negative(x)))

def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)

if not np.isfinite(1e308):
    raise ValueError