from family_tree.domain.errors import InvalidInput


def unreadable(message: str) -> InvalidInput:
    return InvalidInput("gedcom.unreadable", message)


def too_large(message: str) -> InvalidInput:
    return InvalidInput("gedcom.too_large", message)


def too_many_lines(message: str) -> InvalidInput:
    return InvalidInput("gedcom.too_many_lines", message)


def line_too_long(message: str) -> InvalidInput:
    return InvalidInput("gedcom.line_too_long", message)
