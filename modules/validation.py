import numpy as np

def validate_number(value, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        try:
            new = float(value)
            return True, new
        except ValueError:
            return False, f"Not a number, type {value.__class__}"
    if np.isnan(value) or np.isinf(value):
        return False, "Not a finite number"
    if value < 0 or (value == 0 and not allow_zero):
        return False, "Must be positive"
    return True, value

def require_number(x,y=False):
    if isinstance(x,list):
        nums = []
        for number in x:
            a,_ = validate_number(number,y)
            if not a:
                raise ValueError(f"{number}, {_}")
            else:
                nums.append(number)

        return nums
    else:
        a, _ = validate_number(x, y)
        if not a:
            raise ValueError(f"{x}, {_}")
        return _

def is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)

def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)

if __name__ == "__main__":
    require_number("5")