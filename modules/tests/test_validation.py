from modules.validation import *
import pytest

@pytest.mark.parametrize("x,allow_zero,negative,expected",[
    (["1","2","3"],False,False,[1,2,3]),
    (-1,False,True,-1),
    ("10",False,False,10),
    ("-5",False,True,-5),
    ([1,"2",3],False,False,[1,2,3]),
    (0,True,False,0),
    ("0",True,False,0),
])
def test_require_number(x, allow_zero, negative, expected):
    result = require_number(x, allow_zero, negative)
    assert result == expected

def test_inf():
    require_number(1e308)

@pytest.mark.parametrize("x,allow_zero,negative", [
    ("yes",False,False),
    (None,False,False),
    (True,False,False),
    (-123,False,False),
    (0,False,False),
    (float("nan"),False,False),
    (float("inf"),False,False),
    (0, False, True)
])
def test_value_error(x,allow_zero,negative):
    with pytest.raises(ValueError):
        require_number(x,allow_zero,negative)

@pytest.mark.parametrize("value,allow_zero,negative", [
    (None,True,True),
    (True,False,False),
    (float("inf"),False,False),
    (float("nan"),False,False),
])
def test_validate_false(value,allow_zero,negative):
    valid,error = validate_number(value,allow_zero,negative)
    assert not valid