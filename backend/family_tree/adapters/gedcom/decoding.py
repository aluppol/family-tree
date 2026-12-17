import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from functools import partial

from family_tree.adapters.gedcom.ansel import decode_ansel
from family_tree.adapters.gedcom.errors import line_too_long, unreadable
from family_tree.adapters.gedcom.limits import MAX_LINE_BYTES, MEGABYTE

type Decoder = Callable[[bytes], str]

_UTF8_BYTE_ORDER_MARK = b"\xef\xbb\xbf"
_UTF16_BYTE_ORDER_MARKS = (b"\xff\xfe", b"\xfe\xff")
_UTF8: Decoder = partial(bytes.decode, encoding="utf-8")
_DECODERS_BY_CHARSET: Mapping[str, Decoder] = {
    "UTF-8": _UTF8,
    "ASCII": partial(bytes.decode, encoding="ascii"),
    "ANSEL": decode_ansel,
}
_DECLARED_CHARSET = re.compile(rb"(?:^|[\r\n])[ \t]*1[ \t]+CHAR[ \t]+([^\r\n]*)")
_DEFAULT_CHARSET = "UTF-8"
_LINE_BREAK = re.compile(rb"\r\n|\r|\n")


@dataclass(frozen=True, slots=True, kw_only=True)
class EncodedText:
    body: bytes
    start: int
    decoder: Decoder

    def line_count(self) -> int:
        return _line_breaks_in_bytes(self.body) + 1

    def lines(self) -> Iterator[str]:
        start, number = self.start, 1
        for line_break in _LINE_BREAK.finditer(self.body, self.start):
            yield self._line(number, start, line_break.start())
            start, number = line_break.end(), number + 1
        yield self._line(number, start, len(self.body))

    def _line(self, number: int, start: int, end: int) -> str:
        if end - start > MAX_LINE_BYTES:
            raise line_too_long(f"Line {number} is longer than {MAX_LINE_BYTES // MEGABYTE} MB.")
        try:
            return self.decoder(self.body[start:end])
        except UnicodeDecodeError as error:
            encoding = error.encoding.upper()
            raise unreadable(f"Line {number} contains a byte that is not valid {encoding}.") from error


def encoded_text(encoded: bytes) -> EncodedText:
    if encoded.startswith(_UTF8_BYTE_ORDER_MARK):
        return EncodedText(body=encoded, start=len(_UTF8_BYTE_ORDER_MARK), decoder=_UTF8)
    if encoded.startswith(_UTF16_BYTE_ORDER_MARKS):
        return EncodedText(body=_utf8_from_utf16(encoded), start=0, decoder=_UTF8)
    return EncodedText(body=encoded, start=0, decoder=_declared_decoder(encoded))


def _utf8_from_utf16(encoded: bytes) -> bytes:
    try:
        return encoded.decode("utf-16").encode("utf-8")
    except UnicodeDecodeError as error:
        line_number = _line_breaks_in_text(encoded[: error.start].decode("utf-16")) + 1
        encoding = error.encoding.upper()
        raise unreadable(f"Line {line_number} contains a byte that is not valid {encoding}.") from error


def _declared_decoder(encoded: bytes) -> Decoder:
    declaration = _DECLARED_CHARSET.search(encoded)
    declared = "" if declaration is None else declaration[1].decode("latin-1").strip().upper()
    charset = declared or _DEFAULT_CHARSET
    decoder = _DECODERS_BY_CHARSET.get(charset)
    if decoder is None:
        raise unreadable(f"The character set '{charset}' is not supported; save the file as UTF-8.")
    return decoder


def _line_breaks_in_bytes(body: bytes) -> int:
    return body.count(b"\n") + body.count(b"\r") - body.count(b"\r\n")


def _line_breaks_in_text(text: str) -> int:
    return text.count("\n") + text.count("\r") - text.count("\r\n")
