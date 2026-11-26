from unittest.mock import patch

class Calculator:
    def add(self, a, b):
        return a + b

calculator = Calculator()

print(calculator.add(2, 3))  # 5

with patch.object(Calculator, "add", return_value=100):
    print(calculator.add(2, 3))  # 100
    print(calculator.add(8, 9))  # 100

print(calculator.add(2, 3))  # 5