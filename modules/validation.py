import numpy as np

def validate_number(value, allow_zero=False,negative=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)) or value is None:
        try:
            if isinstance(value,bool):
                return False, f"Not a number, type {value.__class__}"
            value = float(value)
        except ValueError, TypeError:
            return False, f"Not a number, type {value.__class__}"
    if np.isnan(value) or np.isinf(value):
        return False, "Not a finite number"
    if value < 0 or (value == 0 and not allow_zero):
        if not negative:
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

def sigmoid(x):
    x = require_number(x,False,False)
    return 1 / (1+np.e**(np.negative(x)))

def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)