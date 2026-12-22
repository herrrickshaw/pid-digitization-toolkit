"""Plain-English reading of instrument letters, following the usual ISA-5.1 convention.
Sites bend the convention, so this is a reading aid: check it against the legend sheet."""

MEASURED = {"A": "Analysis", "B": "Burner / flame", "C": "Conductivity", "D": "Density", "E": "Voltage", "F": "Flow",
            "G": "Gauging / position", "H": "Hand", "I": "Current", "J": "Power", "K": "Time", "L": "Level", "M": "Moisture",
            "P": "Pressure", "Q": "Quantity", "R": "Radiation", "S": "Speed", "T": "Temperature", "V": "Vibration",
            "W": "Weight", "Y": "Event / state", "Z": "Position"}
MODIFIER = {"D": "differential", "F": "ratio"}
FUNCTION = {"A": "alarm", "C": "control", "E": "element", "G": "gauge", "I": "indicate", "K": "control station",
            "R": "record", "S": "switch", "T": "transmit", "V": "valve", "Y": "relay / compute"}
LEVEL = {"HH": "high-high", "LL": "low-low", "H": "high", "L": "low"}


def decode(fn):
    """("LDAH") -> ("Level differential", "alarm high"). Unknown letters give ("", "") rather than a guess."""
    if not fn or len(fn) < 2 or fn[0] not in MEASURED:
        return "", ""
    what, rest = MEASURED[fn[0]], fn[1:]
    if len(rest) > 1 and rest[0] in MODIFIER:
        what, rest = f"{what} {MODIFIER[rest[0]]}", rest[1:]
    level = next((v for k, v in LEVEL.items() if len(rest) > len(k) and rest.endswith(k)), "")
    if level:
        rest = rest[:-2 if "-" in level else -1]
    if not all(c in FUNCTION for c in rest):
        return "", ""
    return what, " ".join([FUNCTION[c] for c in rest] + ([level] if level else []))
