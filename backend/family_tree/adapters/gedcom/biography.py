from collections.abc import Sequence
from dataclasses import dataclass, replace

from family_tree.adapters.gedcom.limits import MAX_VALUE_CHARACTERS
from family_tree.adapters.gedcom.mapped import Mapped, broken_reference, skipped_at
from family_tree.adapters.gedcom.nodes import VOID_POINTER, GedcomFile, GedcomNode
from family_tree.domain.interchange import NOTHING_SKIPPED, SkippedRecords
from family_tree.domain.people import MAX_BIOGRAPHY_LENGTH

NOTE_SEPARATOR = "\n\n"


@dataclass(frozen=True, slots=True, kw_only=True)
class NoteBudget:
    most_characters: int
    characters_left: int

    def has_room_for(self, biography: str) -> bool:
        return len(biography) <= self.characters_left

    def after(self, biography: str) -> "NoteBudget":
        return replace(self, characters_left=self.characters_left - len(biography))


def note_budget_of(most_characters: int) -> NoteBudget:
    return NoteBudget(most_characters=most_characters, characters_left=most_characters)


def map_biography(individual: GedcomNode, key: str, gedcom: GedcomFile, budget: NoteBudget) -> Mapped[str]:
    notes = _joined_notes(individual.children_tagged("NOTE", "SNOTE"), key, gedcom)
    biography = notes.value[:MAX_BIOGRAPHY_LENGTH]
    if not budget.has_room_for(biography):
        return Mapped("", notes.skipped.followed_by(_left_out(key, budget)))
    if len(notes.value) > MAX_BIOGRAPHY_LENGTH:
        reason = f"The notes are shortened to {MAX_BIOGRAPHY_LENGTH:,} characters."
        return Mapped(biography, notes.skipped.followed_by(skipped_at(f"{key} NOTE", reason)))
    return Mapped(biography, notes.skipped)


def _left_out(key: str, budget: NoteBudget) -> SkippedRecords:
    total = f"{budget.most_characters:,}"
    reason = f"The notes are left out: the notes of this file add up to more than {total} characters."
    return skipped_at(f"{key} NOTE", reason)


def _joined_notes(notes: Sequence[GedcomNode], key: str, gedcom: GedcomFile) -> Mapped[str]:
    pieces: list[str] = []
    room = MAX_VALUE_CHARACTERS
    skipped = NOTHING_SKIPPED
    for note in notes:
        text = _note_text(note, key, gedcom)
        skipped = skipped.followed_by(text.skipped)
        if text.value and room > 0:
            piece = (NOTE_SEPARATOR if pieces else "") + text.value[:room]
            pieces.append(piece[:room])
            room -= len(piece)
    return Mapped("".join(pieces), skipped)


def _note_text(note: GedcomNode, key: str, gedcom: GedcomFile) -> Mapped[str]:
    if note.pointer is None:
        return Mapped(note.value)
    if note.pointer == VOID_POINTER:
        return Mapped("")
    shared_note = gedcom.resolve(note.pointer, "NOTE", "SNOTE")
    if shared_note is None:
        return Mapped("", broken_reference(f"{key} {note.tag}", note.pointer, "note"))
    return Mapped(shared_note.value)
