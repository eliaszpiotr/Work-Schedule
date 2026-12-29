from datetime import date, timedelta
from itertools import batched

from PySide6.QtCore import QPointF, QRectF

from work_scheduler.export.paint import (
    CLOSED_FILL,
    HAIRLINE,
    HEADER_FILL,
    HOLIDAY_FILL,
    HOLIDAY_INK,
    INK,
    LEFT,
    MUTED,
    RIGHT,
    SATURDAY_FILL,
    SUNDAY_FILL,
    Sheet,
)
from work_scheduler.i18n import Language, month_name, month_short, translate, weekday_short
from work_scheduler.services.absence import ABSENCE_LABELS, display_absence
from work_scheduler.services.report import Person, ScheduleReport
from work_scheduler.services.schedule_service import DayInfo
from work_scheduler.services.time_text import format_hours, format_range

# The whole period has to land on one sheet, so nothing here may grow without limit.
MAX_ROW_HEIGHT = 26
MAX_CELL_HEIGHT = 86
DATE_COLUMN_SHARE = 0.13
TOTALS_BAR = 46
SATURDAY, SUNDAY = 5, 6


def day_fill(info: DayInfo):  # noqa: ANN201 - QColor or nothing
    """The background a day earns, on every page that draws days.

    Whether anyone works is not part of it. A free Thursday is an ordinary day with an
    empty box; shading it would say the pharmacy was shut, which it was not.
    """
    if info.holiday:
        return HOLIDAY_FILL
    if info.day.weekday() == SATURDAY:
        return SATURDAY_FILL
    if info.day.weekday() == SUNDAY:
        return SUNDAY_FILL
    if info.closed:
        return CLOSED_FILL
    return None


def open_runs(days: list[DayInfo]) -> list[tuple[int, int]]:
    """The stretch of rows the column rules cross: all of them, in one piece.

    A holiday used to break the run so its name could span the row untouched, but the
    gap read as a hole punched through the table. The name now stays inside one cell,
    and the rules are drawn continuously across the complete period.
    """
    return [(0, len(days))] if days else []


def period_words(report: ScheduleReport) -> str:
    """The period as a person would say it: "25 sierpnia – 1 września 2026"."""
    start, end, lang = report.start_date, report.end_date, report.language
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.day}–{end.day} {month_name(start.month, lang)} {start.year}"
    if start.year == end.year:
        return (
            f"{start.day} {month_name(start.month, lang)} – "
            f"{end.day} {month_name(end.month, lang)} {start.year}"
        )
    return report.period


LEGEND_ROW = 15


def _legend(codes: set[str], language: Language) -> list[str]:
    entries = [
        f"{display_absence(code, language)} — {translate(f'absence.{code}', language)}"
        for code in ABSENCE_LABELS
        if code in codes
    ]
    return [" · ".join(row) for row in batched(entries, 4)]


def _draw_legend(sheet: Sheet, lines: list[str]) -> None:
    y = sheet.height - len(lines) * LEGEND_ROW - 2
    for line in lines:
        sheet.shrunk_text(QRectF(0, y, sheet.width, LEGEND_ROW), line, sheet.font(7.6), MUTED, LEFT)
        y += LEGEND_ROW


def draw_grid(sheet: Sheet, report: ScheduleReport, *, totals: bool) -> None:
    """Days down the side, people across the top — the whole period on one sheet."""
    lang = report.language
    top = sheet.heading(
        report.name,
        f"{period_words(report)} · {translate('count.people', lang, count=len(report.people))}",
        translate("export.generated_on", lang, date=f"{date.today():%d.%m.%Y}") if totals else "",
    )

    columns = max(len(report.people), 1)
    legend = _legend({code for person in report.people for code in person.absences.values()}, lang)
    reserved = max(18, len(legend) * LEGEND_ROW + 3)
    head_units = 1.8 if totals else 1.2
    units = len(report.days) + head_units + (1.4 if totals else 0)
    row_height = min((sheet.height - top - reserved) / units, MAX_ROW_HEIGHT)
    head_height = row_height * head_units

    date_width = sheet.width * DATE_COLUMN_SHARE
    column = (sheet.width - date_width) / columns
    body_size = min(row_height * 0.62, 11)
    date_size = min(row_height * 0.6, 10.4)

    y = top
    sheet.fill(QRectF(0, y, sheet.width, head_height), HEADER_FILL)
    for index, person in enumerate(report.people):
        x = date_width + index * column
        if not totals:
            # The wall copy names people and nothing else: everyone reading it knows
            # who is a pharmacist, and the trade is only there for checking cover.
            sheet.shrunk_text(
                QRectF(x, y, column, head_height), person.name, sheet.font(11, bold=True)
            )
            continue

        box = QRectF(x, y, column, head_height * 0.58)
        sheet.shrunk_text(box, person.name, sheet.font(min(head_height * 0.34, 10.5), bold=True))
        sheet.text(
            QRectF(x, y + head_height * 0.55, column, head_height * 0.42),
            person.profession,
            sheet.font(min(head_height * 0.27, 8)),
            MUTED,
        )
    y += head_height
    sheet.rule(y)

    for day in report.days:
        row = QRectF(0, y, sheet.width, row_height)
        fill = day_fill(day)
        if fill is not None:
            sheet.fill(row, fill)

        ink = HOLIDAY_INK if day.holiday else INK
        sheet.text(
            QRectF(8, y, date_width * 0.58, row_height),
            f"{day.day:%d.%m}",
            sheet.font(date_size, bold=True),
            ink,
            LEFT,
        )
        sheet.text(
            QRectF(date_width * 0.58, y, date_width * 0.4, row_height),
            weekday_short(day.day.weekday(), lang),
            sheet.font(date_size * 0.86),
            HOLIDAY_INK if day.holiday else MUTED,
            LEFT,
        )

        if day.closed and day.holiday:
            # Keep the holiday name inside one ordinary cell. It used to sit on a
            # patch spanning the table, which erased every column rule underneath it.
            # A regular cell preserves exactly the same grid on holidays as on every
            # other day, in both print languages.
            label_column = (columns - 1) // 2
            label_person = (
                report.people[label_column] if label_column < len(report.people) else None
            )
            if label_person is None or (
                day.day not in label_person.shifts and day.day not in label_person.absences
            ):
                sheet.shrunk_text(
                    QRectF(date_width + label_column * column, y, column, row_height),
                    day.holiday,
                    sheet.font(min(body_size, 9.4)),
                    HOLIDAY_INK,
                )
        for index, person in enumerate(report.people):
            hours = person.shifts.get(day.day)
            absence = person.absences.get(day.day)
            if hours is None and absence is None:
                continue
            cell = QRectF(date_width + index * column, y, column, row_height)
            value = (
                format_range(*hours)
                if hours is not None
                else display_absence(absence, report.language)
            )
            sheet.shrunk_text(cell, value, sheet.font(body_size))
        y += row_height
        sheet.rule(y)

    if totals:
        height = row_height * 1.4
        sheet.fill(QRectF(0, y, sheet.width, height), HEADER_FILL)
        sheet.rule(y, INK, 1.6)
        sheet.text(
            QRectF(8, y, date_width, height), "Razem", sheet.font(date_size, bold=True), INK, LEFT
        )
        for index, person in enumerate(report.people):
            sheet.text(
                QRectF(date_width + index * column, y, column, height),
                format_hours(person.minutes),
                sheet.font(min(body_size * 1.05, 11), bold=True),
            )
        y += height

    spans = [(top, top + head_height)]
    spans += [
        (top + head_height + first * row_height, top + head_height + last * row_height)
        for first, last in open_runs(report.days)
    ]
    if totals:
        spans.append((y - row_height * 1.4, y))

    for index in range(columns + 1):
        x = date_width + index * column
        for upper, lower in spans:
            sheet.painter.drawLine(QPointF(x, upper), QPointF(x, lower))

    _draw_legend(sheet, legend)


def draw_person(sheet: Sheet, report: ScheduleReport, person: Person) -> None:
    """One person's own sheet: a single run of weeks, whatever months it crosses.

    Nothing says what they do for a living — they know. The calendar carries straight
    through a month boundary, because the schedule is one stretch of time and splitting
    it into two calendars only makes the reader find their place twice.
    """
    lang = report.language
    top = sheet.heading(person.name, period_words(report), "")
    days = {info.day: info for info in report.days}

    monday = report.start_date - timedelta(days=report.start_date.weekday())
    weeks = (report.start_date.weekday() + len(report.days) + 6) // 7
    column = sheet.width / 7
    labels = 26
    legend = _legend(set(person.absences.values()), lang)
    available = (
        sheet.height - top - labels - TOTALS_BAR - (len(legend) * LEGEND_ROW + 3 if legend else 0)
    )
    cell_height = min(available / max(weeks, 1), MAX_CELL_HEIGHT)

    # A filled band, not a second heavy rule: one already sits under the heading, and
    # two dark lines a few points apart read as a collision even when nothing touches.
    y = top
    sheet.fill(QRectF(0, y, sheet.width, labels), HEADER_FILL)
    for index in range(7):
        sheet.text(
            QRectF(index * column, y, column, labels),
            weekday_short(index, lang).upper(),
            sheet.font(8.8, bold=True),
            MUTED,
        )
    y += labels

    for slot in range(weeks * 7):
        day = monday + timedelta(days=slot)
        if not report.start_date <= day <= report.end_date:
            continue
        rect = QRectF((slot % 7) * column, y + (slot // 7) * cell_height, column, cell_height)
        _calendar_cell(sheet, rect, day, person, days.get(day), lang)

    y += weeks * cell_height + 16
    sheet.rule(y, INK, 1.6)
    sheet.text(
        QRectF(0, y + 8, sheet.width, 26),
        translate("export.total_for_period", report.language),
        sheet.font(10.4),
        MUTED,
        LEFT,
    )
    sheet.text(
        QRectF(0, y + 4, sheet.width, 30),
        format_hours(person.minutes),
        sheet.font(15, bold=True),
        INK,
        RIGHT,
    )
    _draw_legend(sheet, legend)


def _calendar_cell(  # noqa: ANN001 - info is a DayInfo or nothing
    sheet: Sheet, rect: QRectF, day: date, person: Person, info, lang: Language
) -> None:
    hours = person.shifts.get(day)
    holiday = info is not None and info.holiday
    fill = day_fill(info) if info is not None else None
    if fill is not None:
        sheet.fill(rect, fill)
    sheet.outline(rect, HAIRLINE)

    # The month is named only where it turns over, so a period reaching into September
    # reads as one run of days rather than as two calendars.
    number = f"{day.day} {month_short(day.month, lang)}" if day.day == 1 else str(day.day)
    sheet.text(
        QRectF(rect.x() + 8, rect.y() + 4, rect.width() - 16, 18),
        number,
        sheet.font(9.4, bold=True),
        HOLIDAY_INK if holiday else MUTED,
        LEFT,
    )

    if hours is not None:
        start, end = hours
        sheet.shrunk_text(
            QRectF(rect.x(), rect.y() + rect.height() * 0.3, rect.width(), rect.height() * 0.42),
            format_range(start, end),
            sheet.font(min(rect.height() * 0.2, 13), bold=True),
        )
        sheet.text(
            QRectF(rect.x(), rect.y() + 4, rect.width() - 8, 18),
            format_hours(_minutes(hours)),
            sheet.font(8.2),
            MUTED,
            RIGHT,
        )
    elif day in person.absences:
        sheet.shrunk_text(
            QRectF(rect.x() + 4, rect.y() + rect.height() * 0.34, rect.width() - 8, 18),
            display_absence(person.absences[day], lang),
            sheet.font(10, bold=True),
        )
    elif holiday:
        sheet.shrunk_text(
            QRectF(rect.x() + 4, rect.y() + rect.height() * 0.34, rect.width() - 8, 18),
            info.holiday,
            sheet.font(8.6),
            HOLIDAY_INK,
        )


def _minutes(hours) -> int:  # noqa: ANN001 - a pair of times
    start, end = hours
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
