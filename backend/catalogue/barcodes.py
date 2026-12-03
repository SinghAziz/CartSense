"""EAN-13 encoding and a printable SVG sheet.

The demo needs barcodes that a real scanner (and the webcam decoder) accepts,
not a picture of a barcode. EAN-13 is enough: 13 digits, one check digit, 95 modules.
"""

L = {
    "0": "0001101",
    "1": "0011001",
    "2": "0010011",
    "3": "0111101",
    "4": "0100011",
    "5": "0110001",
    "6": "0101111",
    "7": "0111011",
    "8": "0110111",
    "9": "0001011",
}
G = {
    "0": "0100111",
    "1": "0110011",
    "2": "0011011",
    "3": "0100001",
    "4": "0011101",
    "5": "0111001",
    "6": "0000101",
    "7": "0010001",
    "8": "0001001",
    "9": "0010111",
}
R = {
    "0": "1110010",
    "1": "1100110",
    "2": "1101100",
    "3": "1000010",
    "4": "1011100",
    "5": "1001110",
    "6": "1010000",
    "7": "1000100",
    "8": "1001000",
    "9": "1110100",
}
PARITY = {
    "0": "LLLLLL",
    "1": "LLGLGG",
    "2": "LLGGLG",
    "3": "LLGGGL",
    "4": "LGLLGG",
    "5": "LGGLLG",
    "6": "LGGGLL",
    "7": "LGLGLG",
    "8": "LGLGGL",
    "9": "LGGLGL",
}


def check_digit(body):
    """The 13th digit for a 12-digit EAN-13 body."""
    if len(body) != 12 or not body.isdigit():
        raise ValueError("EAN-13 body must be 12 digits")
    total = sum(
        int(digit) * (3 if index % 2 else 1) for index, digit in enumerate(body)
    )
    return str((10 - total % 10) % 10)


def ean13(body):
    """The full 13-digit code for a 12-digit body."""
    return body + check_digit(body)


def is_valid(code):
    return len(code) == 13 and code.isdigit() and check_digit(code[:12]) == code[12]


def modules(code):
    """The 95-module bit pattern, including start, middle and end guards."""
    if not is_valid(code):
        raise ValueError(f"not a valid EAN-13: {code}")
    first, left, right = code[0], code[1:7], code[7:]
    parity = PARITY[first]
    left_bits = "".join(
        (L if kind == "L" else G)[digit] for kind, digit in zip(parity, left)
    )
    right_bits = "".join(R[digit] for digit in right)
    return "101" + left_bits + "01010" + right_bits + "101"


def ean13_svg(code, module=2, bar_height=70, quiet=10):
    """A scannable SVG with the EAN-13 quiet zones."""
    bits = modules(code)
    width = (len(bits) + 2 * quiet) * module
    height = bar_height + 12
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="EAN-13 {code}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
    ]
    for index, bit in enumerate(bits):
        if bit == "1":
            x = (quiet + index) * module
            parts.append(
                f'<rect x="{x}" y="0" width="{module}" height="{bar_height}" fill="#000000"/>'
            )
    parts.append(
        f'<text x="{width / 2}" y="{height - 1}" text-anchor="middle" '
        f'font-family="monospace" font-size="10">{code}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)
