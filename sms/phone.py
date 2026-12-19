"""Iranian mobile numbers: the only kind the SMS panel delivers to."""


def normalize_mobile(phone):
    """
    09xxxxxxxxx for an Iranian mobile number, "" for anything else.
    Persian / Arabic digits become 0-9; +98..., 0098... and 9xxxxxxxxx are accepted.
    """
    digits = "".join(str(int(c)) for c in str(phone or "") if c.isdecimal())
    if digits.startswith("0098") and len(digits) == 14:
        digits = "0" + digits[4:]
    elif digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    return digits if len(digits) == 11 and digits.startswith("09") else ""
