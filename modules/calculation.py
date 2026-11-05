import numpy as np

def validate_number(value, allow_zero=False):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        return False, "Not a number"
    if np.isnan(value) or np.isinf(value):
        return False, "Not a finite number"
    if value < 0 or (value == 0 and not allow_zero):
        return False, "Must be positive"
    return True, value