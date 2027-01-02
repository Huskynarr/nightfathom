"""Presentation of one night: the same slides as PowerPoint, PDF or images.

A slide is a list of texts, lines and charts on a canvas of 1920 x 1080. Two small renderers at the end turn it into
PDF and images (Matplotlib) or into PowerPoint with texts that can be edited (python-pptx, optional).
"""

from __future__ import annotations

import io
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from nightfathom.analysis import DREAM_PERCENT, smooth, smooth_in_bed
from nightfathom.i18n import _, characters, date, number, percent
from nightfathom.page import bed_clock, hours, in_bed, moment
from nightfathom.storage import runs

W, H, MARGIN = 1920, 1080, 128
USUAL = (11.8, 19.2)         # breaths per minute asleep, 90% range of healthy adults (Natarajan 2021)
ASCENT, LINE = 0.97, 1.22    # first baseline and line height as multiples of the font size


class Slide:
    def __init__(self, title: str, title_size=64, title_top=112, title_width=W - 2 * MARGIN):
        self.title, self.items = title, []
        self.text(MARGIN, title_top, title_width, title, size=title_size, bold=True, color="ink", role="title")

    def text(self, x, y, width, text, size=32, bold=False, color="gray", role="text"):
        self.items.append((role, x, y, width, {"text": text, "size": size, "bold": bold, "color": color}))

    def line(self, x, y, width, color="line"):
        self.items.append(("line", x, y, width, {"color": color}))

    def chart(self, x, y, width, height, draw, alt, left=70, top=14, bottom=52):
        """draw(ax, colors) fills the axes. left, top and bottom leave room for the labels, all in canvas pixels."""
        self.items.append(("chart", x, y, width, {"height": height, "draw": draw, "alt": alt, "left": left, "top": top, "bottom": bottom}))


# ------------------------------------------------------------------ content
def _clock(when: datetime) -> str:
    return f"{when.hour}:{when:%M}"


def _minute(when: datetime) -> datetime:
    """Rounded to full minutes, so that start, end and duration fit together."""
    return (when + timedelta(seconds=30)).replace(second=0, microsecond=0)


def _span(a: datetime, b: datetime) -> str:
    return _("{low} to {high}", low=_clock(_minute(a)), high=_clock(_minute(b)))


class _Night:
    """Result of a night with times as hours after midnight of the day it began."""

    def __init__(self, r: dict):
        self.r, self.began, (self.start, self.end) = r, moment(r["start"]), in_bed(r)
        self.midnight = datetime.combine(self.began.date(), datetime.min.time())
        n, series = len(r["status"]), r["series"]
        array = lambda values: np.array([np.nan if value is None else value for value in values], float)
        self.x = self.hour(self.began) + (np.arange(n) + 0.5) * r["segment_s"] / 3600
        self.rate, self.variation, self.moving = (array(series[key]) for key in ("breathing", "variation", "moving_s"))
        self.in_bed = np.array([s != "-" for s in r["status"]])

    def hour(self, when: datetime) -> float:
        return (when - self.midnight).total_seconds() / 3600

    def at(self, segment) -> datetime:
        return self.began + timedelta(seconds=int(segment) * self.r["segment_s"])

    def axes(self, ax, color, labels=True):
        """Plain time axis from lying down to getting up."""
        ax.set_xlim(self.hour(self.start), self.hour(self.end))
        first, last = ax.get_xlim()
        ticks = np.arange(np.ceil(first + 0.15), last - 0.1)
        if len(ticks) > 10:
            ticks = ticks[::2]
        ax.set_xticks(ticks, [f"{int(t) % 24}:00" for t in ticks] if labels else [""] * len(ticks))
        ax.grid(axis="y", color=color["line"], lw=1)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, labelsize=12, colors=color["gray"], pad=7)
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.spines["bottom"].set_color(color["axis"])


def _cover(night) -> Slide:
    from matplotlib.colors import LinearSegmentedColormap

    slide = Slide(_("One night with the Kinect"), title_size=104, title_top=300, title_width=860)
    slide.text(MARGIN, 600, 700, _("Sleep measured with a depth camera that stores only distances, no images"), size=36)
    start, end = bed_clock(night.r)
    slide.text(MARGIN, 920, 860, _("Night of {date}, {start} to {end}", date=date(start), start=_clock(start), end=_clock(end)),
               size=28, color="breath")
    distance = np.array(night.r["map"]["distance_mm"], float)
    distance[distance == 0] = np.nan

    def draw(ax, color):
        near = LinearSegmentedColormap.from_list("near", color["heat"][::-1])
        low, high = np.nanpercentile(distance, [2, 98]) if np.isfinite(distance).any() else (0, 1)
        ax.imshow(distance, cmap=near.with_extremes(bad=color["background"]), vmin=low, vmax=max(high, low + 1), aspect="auto")
        ax.set_axis_off()

    slide.chart(1032, 180, 800, 720, draw, _("The bed as the camera sees it: a grid of 40 × 36 distances"), left=0, top=0, bottom=0)
    return slide


def _glance(night) -> Slide:
    r, slide = night.r, Slide(_("The night at a glance"))
    figures = ((hours(r["in_bed_min"]), _("in bed")), (percent(r["calm_percent"]), _("calm")),
               (str(r["movements"]), _("larger movements")), (number(r["breathing"]["median"]), _("breaths per minute")))
    for i, (value, name) in enumerate(figures):
        slide.text(MARGIN + 424 * i, 240, 410, value, size=64, bold=True, color="ink")
        slide.text(MARGIN + 424 * i, 322, 410, name, size=28)

    def breathing(ax, color):
        curve = np.where(night.in_bed, smooth(night.rate, 5), np.nan)
        night.axes(ax, color, labels=False)
        ax.plot(night.x, curve, color=color["breath"], lw=2.4, solid_capstyle="round")
        low, high = (np.nanmin(curve), np.nanmax(curve)) if np.isfinite(curve).any() else USUAL
        ax.set_ylim(low - 1.5, high + 1.5)
        ax.yaxis.set_major_locator(_locator(4))

    def movement(ax, color):
        night.axes(ax, color)
        ax.bar(night.x, night.moving, width=r["segment_s"] / 3600, color=color["restless"], edgecolor=color["restless"], lw=0.5)
        ax.set_ylim(0, 30)
        ax.set_yticks([15, 30])

    slide.text(MARGIN, 424, 900, _("Breaths per minute"), size=28, bold=True, color="ink")
    slide.chart(MARGIN, 466, W - 2 * MARGIN, 244, breathing, _("Breaths per minute over the night"), bottom=12)
    slide.text(MARGIN, 744, 900, _("Movement (seconds per 30 s)"), size=28, bold=True, color="ink")
    slide.chart(MARGIN, 786, W - 2 * MARGIN, 194, movement, _("Seconds with movement over the night"))
    return slide


def _locator(count):
    from matplotlib.ticker import MaxNLocator
    return MaxNLocator(count, integer=True)


def _dreams(night) -> Slide:
    r, watch = night.r, night.r["watch"]
    count = len(r["dreams"])
    if watch and watch["rem_phases"]:
        title = _("{found} of {all} REM phases of the watch found", found=watch["rem_found"], all=watch["rem_phases"])
    elif count > 1:
        title = _("{count} phases that look like REM sleep", count=count)
    else:
        title = _("One phase that looks like REM sleep") if count else _("No clear sign of REM sleep")
    slide = Slide(title)
    below_title = _("Variation of the breath intervals, smoothed. Irregular means {percent} or more.",
                    percent=number(DREAM_PERCENT) + percent(0)[1:])
    if watch and watch["rem_phases"]:
        below_title += " " + _("Violet: REM sleep according to the watch.")
    slide.text(MARGIN, 212, W - 2 * MARGIN, below_title)
    curve = smooth_in_bed(night.variation, night.in_bed)

    def draw(ax, color):
        night.axes(ax, color)
        top = max(22, 1.15 * np.nanmax(curve)) if np.isfinite(curve).any() else 22
        ax.set_ylim(0, top)
        ax.set_yticks([10, 20], [percent(10), percent(20)])
        for phase in (watch or {}).get("rem", ()):
            a, b = night.hour(moment(phase["start"])), night.hour(moment(phase["end"]))
            ax.axvspan(a, b, color=color["dream"], alpha=0.3, lw=0)
            ax.axvspan(a, b, ymin=0.95, color=color["dream"], lw=0)
        for phase in r["dreams"]:
            a, b = (round((moment(phase[key]) - night.began).total_seconds() / r["segment_s"]) for key in ("start", "end"))
            ax.fill_between(night.x[a:b], 0, curve[a:b], color=color["breath"], alpha=0.45, lw=0)
        ax.axhline(DREAM_PERCENT, color=color["gray"], lw=1, ls=(0, (5, 4)))
        ax.plot(night.x, curve, color=color["breath"], lw=2.4, solid_capstyle="round")

        first, last = ax.get_xlim()
        edge = 0.05 * (last - first)                     # labels keep this distance from both ends
        inside = lambda x: min(max(x, first + edge), last - edge)
        below = dict(transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=13, clip_on=False)
        if watch and watch["rem_phases"]:                # start according to both devices
            for phase, offset in zip(watch["rem"], watch["start_offset_min"]):
                start = moment(phase["start"])
                middle = inside(night.hour(start) + (moment(phase["end"]) - start).total_seconds() / 7200)
                kinect = _clock(start + timedelta(minutes=offset)) if offset is not None else "–"
                ax.text(middle, -0.17, _("Watch {time}", time=_clock(start)), color=color["gray"], **below)
                ax.text(middle, -0.26, _("Kinect {time}", time=kinect), color=color["ink"], weight="bold", **below)
            return
        previous = None
        for phase in r["dreams"]:                        # start of every phase, and the time in between
            start = night.hour(moment(phase["start"]))
            if previous is None or start - previous > 0.35:
                ax.text(inside(start), -0.19, _clock(moment(phase["start"])), color=color["ink"], weight="bold", **below)
                if previous is not None and start - previous > 0.9:
                    ax.text((start + previous) / 2, -0.19, _("{m} min", m=round(60 * (start - previous))), color=color["gray"], **below)
                previous = start

    slide.chart(MARGIN, 300, W - 2 * MARGIN, 520, draw, _("Variation of breath intervals over the night"), left=84, bottom=140)
    slide.text(MARGIN, 846, 1400, _("In REM sleep breathing becomes irregular, and a sleep cycle takes about 90 minutes. This is an estimate, "
                                    "not a measurement."), color="ink")
    slide.text(MARGIN, 984, W - 2 * MARGIN, "Oudiette 2018, Scientific Reports · Sleep Foundation, Stages of Sleep", size=24)
    return slide


def _findings(night) -> Slide:
    r, slide = night.r, Slide(_("What stood out"))
    rows = []

    def strip(ax, color):
        ax.set_xlim(night.hour(night.start), night.hour(night.end))
        ax.set_ylim(0, 1)
        ax.set_axis_off()

    if r["twitches"]:
        times = [moment(t) for t in r["twitches"]]

        def twitches(ax, color):
            strip(ax, color)
            ax.axhline(0.5, color=color["axis"], lw=1.5)
            ax.vlines([night.hour(t) for t in times], 0.12, 0.88, color=color["restless"], lw=1.6)

        rows.append((_span(times[0], times[-1]), _("{count} short twitches in series, 5 to 90 seconds apart", count=len(times)),
                     twitches, _("Twitches over the night")))

    if r["pauses"]:
        longest = number(max(p["seconds"] for p in r["pauses"]), 0)
        text = (_("One breathing pause of {seconds} seconds", seconds=longest) if len(r["pauses"]) == 1 else
                _("{count} breathing pauses of 10 s or more, the longest {seconds} seconds", count=len(r["pauses"]), seconds=longest))

        def pauses(ax, color):
            strip(ax, color)
            ax.axhline(0.35, color=color["calm"], lw=14, solid_capstyle="butt")
            for p in r["pauses"]:
                ax.plot(night.hour(moment(p["time"])), 0.82, "v", ms=12, color=color["ink"], clip_on=False)

        when = ", ".join(_clock(moment(p["time"])) for p in r["pauses"][:3]) + (" …" if len(r["pauses"]) > 3 else "")
        rows.append((when, text, pauses, _("Breathing pauses over the night")))
    else:
        rows.append((_("whole night"), _("No breathing pause of 10 s or more"), None, ""))

    if "still_segments" in r:
        still = r["still_segments"]
    else:  # Older reports do not distinguish gaps within a segment.
        still = max(runs(night.in_bed & (night.moving == 0)), key=lambda run: run[1] - run[0], default=None)
    if still and (still[1] - still[0]) * r["segment_s"] >= 600:
        a, b = (night.at(segment) for segment in still)

        def stillness(ax, color):
            strip(ax, color)
            moving = night.in_bed & (night.moving > 0)
            ax.vlines(night.x[moving], 0.12, 0.88, color=color["restless"], lw=1.2)
            ax.plot([night.hour(a), night.hour(b)], [0.5, 0.5], color=color["ink"], lw=2.5, solid_capstyle="butt")

        rows.append((_span(a, b), _("{minutes} minutes without any visible movement", minutes=int((_minute(b) - _minute(a)).total_seconds() // 60)),
                     stillness, _("Movements over the night and the longest still stretch")))

    rate, (low, high) = r["breathing"]["median"], USUAL
    if rate is not None:
        values = dict(rate=number(rate), low=number(low), high=number(high))
        text = (_("{rate} breaths per minute, above the usual range of {low} to {high}", **values) if rate > high else
                _("{rate} breaths per minute, below the usual range of {low} to {high}", **values) if rate < low else
                _("{rate} breaths per minute, within the usual range of {low} to {high}", **values))

        def usual(ax, color):
            ax.set_xlim(min(8, rate - 1), max(24, rate + 1))
            ax.set_ylim(0, 1)
            ax.set_axis_off()
            ax.axhline(0.5, color=color["axis"], lw=1.5)
            ax.plot([low, high], [0.5, 0.5], color=color["calm"], lw=14, solid_capstyle="butt")
            ax.plot(rate, 0.5, "o", ms=13, color=color["ink"])

        rows.append((_("whole night"), text, usual, _("Breathing rate compared with the usual range")))

    for i, (when, text, draw, alt) in enumerate(rows):
        y = 244 + 176 * i
        slide.line(MARGIN, y, W - 2 * MARGIN)
        slide.text(MARGIN, y + 62, 330, when, bold=True, color="ink", size=30)
        slide.text(486, y + 46, 600, text, size=28)
        if draw:
            slide.chart(1132, y + 38, 660, 100, draw, alt, left=0, top=0, bottom=0)
    slide.text(MARGIN, 984, W - 2 * MARGIN, _("Usual: 90% range of healthy adults asleep (Natarajan 2021). None of this is a diagnosis."), size=24)
    return slide


def _limits(night) -> Slide:
    slide = Slide(_("How far to trust this"))
    column = (W - 2 * MARGIN - 96) // 2
    right = MARGIN + column + 96
    for x, title in ((MARGIN, _("Solid")), (right, _("Open"))):
        slide.text(x, 232, column, title, size=36, bold=True, color="ink")
        slide.line(x, 300, column, color="axis")
    facts = ((percent(night.r["signal_percent"]), _("of the time in bed with visible breathing")),
             (number(night.r["breathing"]["median"]), _("breaths per minute, {low} to {high} for the middle 80% of the values",
                                                       low=number(night.r["breathing"]["p10"]), high=number(night.r["breathing"]["p90"]))))
    watch = night.r["watch"]
    offsets = [abs(offset) for offset in (watch or {}).get("start_offset_min", ()) if offset is not None]
    if offsets:
        facts += ((f"{watch['rem_found']}/{watch['rem_phases']}",
                   _("REM phases of the watch found, their starts at most {minutes} min apart", minutes=max(offsets))),)
    for i, (value, text) in enumerate(facts):
        slide.text(MARGIN, 352 + 170 * i, 210, value, size=64, bold=True, color="ink")
        slide.text(MARGIN + 230, 362 + 170 * i, column - 230, text)
    for i, (title, text) in enumerate((
            (_("Sleep apnea"), _("The camera can neither confirm nor rule it out. It does not measure air flow or oxygen.")),
            (_("Sleep stages"), _("REM sleep is estimated from breathing. Only a sleep laboratory measures it.")),
            (_("A single night"), _("One night proves little. Several nights show a pattern.")))):
        slide.text(right, 346 + 206 * i, column, title, bold=True, color="ink")
        slide.text(right, 396 + 206 * i, column, text)
    return slide


def slides_for(r: dict) -> list[Slide]:
    night = _Night(r)
    return [_cover(night), _glance(night), _dreams(night), _findings(night), _limits(night)]


# ------------------------------------------------------------------ PDF and images
def _font() -> str:
    """The first of these fonts that has all characters. What a computer finds under a name can be a fragment of the real font,
    and then there would be boxes instead of umlauts. DejaVu Sans comes with Matplotlib."""
    from matplotlib import font_manager
    fonts = font_manager.fontManager
    installed = {font.name for font in fonts.ttflist}

    def complete(name):
        files = (fonts.findfont(font_manager.FontProperties(family=name, weight=weight)) for weight in ("normal", "bold"))
        return all(font_manager.get_font(file).get_char_index(ord(c)) for file in files for c in characters())

    return next((name for name in ("Segoe UI", "Arial", "Liberation Sans") if name in installed and complete(name)), "DejaVu Sans")


def _wrap(text, width, size, bold, family) -> list[str]:
    """Break lines the way a text box does."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import text_to_path
    font = FontProperties(family=family, weight="bold" if bold else "normal", size=size)
    fits = lambda line: text_to_path.get_text_width_height_descent(line, font, ismath=False)[0] <= width
    lines = [""]
    for word in text.split(" "):
        longer = f"{lines[-1]} {word}".strip()
        if lines[-1] and not fits(longer):
            lines.append(word)
        else:
            lines[-1] = longer
    return lines


def _add_chart(fig, x, y, width, height, page_width, page_height, item, color):
    left, top, bottom = item["left"], item["top"], item["bottom"]
    ax = fig.add_axes([(x + left) / page_width, 1 - (y + height - bottom) / page_height,
                       (width - left) / page_width, (height - top - bottom) / page_height], facecolor="none")
    item["draw"](ax, color)


def _figure(slide, color):
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D

    family = _font()
    fig = Figure(figsize=(W / 144, H / 144), dpi=144, facecolor=color["background"])
    for kind, x, y, width, item in slide.items:
        if kind == "chart":
            _add_chart(fig, x, y, width, item["height"], W, H, item, color)
        elif kind == "line":
            fig.add_artist(Line2D([x / W, (x + width) / W], [1 - y / H] * 2, color=color[item["color"]], lw=1))
        else:
            size = item["size"]
            for i, text in enumerate(_wrap(item["text"], width, size, item["bold"], family)):
                fig.text(x / W, 1 - (y + (ASCENT + LINE * i) * size) / H, text, fontsize=size / 2, family=family,
                         weight="bold" if item["bold"] else "normal", color=color[item["color"]], va="baseline")
    return fig


def _style():
    return {"font.family": _font(), "pdf.fonttype": 42}


def write_pdf(slides, file: Path, color):
    import matplotlib
    from matplotlib.backends.backend_pdf import PdfPages
    logging.getLogger("fontTools").setLevel(logging.ERROR)                  # tells about every table that it leaves out of Segoe UI
    with matplotlib.rc_context(_style()), PdfPages(file, metadata={"Title": slides[0].title, "Creator": "Nightfathom"}) as pdf:
        for slide in slides:
            pdf.savefig(_figure(slide, color), facecolor=color["background"])


def write_png(slides, file: Path, color) -> list[Path]:
    """file: name of the first image, the others count up."""
    import matplotlib
    files = [file.with_name(f"{file.stem}-{i}.png") for i in range(1, len(slides) + 1)]
    with matplotlib.rc_context(_style()):
        for slide, target in zip(slides, files):
            _figure(slide, color).savefig(target, facecolor=color["background"])
    return files


# ------------------------------------------------------------------ PowerPoint
AUTHOR = "Nightfathom"
FONT = "Segoe UI"                                        # part of Windows
SCHEME = {"dk1": "ink", "lt1": "background", "dk2": "gray", "lt2": "tile", "accent1": "breath", "accent2": "restless",
          "accent3": "dream", "accent4": "calm", "accent5": "axis", "accent6": "line", "hlink": "breath", "folHlink": "dream"}

LAYOUTS = ("Title and Content", "Two Content", "Comparison", "Title Only", "Blank")      # of python-pptx' own template


def _px(value) -> int:
    return round(value * 6350)                           # 1920 pixels = 13.33 inches


def _empty_deck(color):
    """A presentation with our colors, font and title in its theme and master, so that slides added by hand match ours."""
    from pptx import Presentation
    from pptx.enum.shapes import PP_PLACEHOLDER
    from pptx.opc.constants import RELATIONSHIP_TYPE
    from pptx.oxml.ns import qn

    deck = Presentation()
    deck.slide_width, deck.slide_height = _px(W), _px(H)
    master = deck.slide_master
    theme = master.part.part_related_by(RELATIONSHIP_TYPE.THEME)
    xml = theme.blob.decode("utf-8")
    for name, key in SCHEME.items():
        xml = re.sub(f"(<a:{name}>).*?(</a:{name}>)", rf'\g<1><a:srgbClr val="{color[key][1:].upper()}"/>\g<2>', xml, count=1, flags=re.S)
    theme._blob = re.sub(r'(<a:latin typeface=")[^"]*', rf"\g<1>{FONT}", xml).encode("utf-8")

    for layout in list(deck.slide_layouts):
        if layout.name not in LAYOUTS:
            deck.slide_layouts.remove(layout)
    stretch = _px(W - 2 * MARGIN) / 8229600              # the layouts are made for 4:3 with margins of 457200
    for base in (master, *deck.slide_layouts):
        for shape in base.placeholders:
            if shape._element.spPr.find(qn("a:xfrm")) is not None:
                shape.left, shape.width = round(_px(MARGIN) + (shape.left - 457200) * stretch), round(shape.width * stretch)
    title, body = (next(shape for shape in master.placeholders if shape.placeholder_format.type == kind)
                   for kind in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.BODY))
    title.top, title.height = _px(112), _px(LINE * 64)
    _plain(title.text_frame)
    _plain(body.text_frame)
    style = master._element.find(f"{qn('p:txStyles')}/{qn('p:titleStyle')}/{qn('a:lvl1pPr')}")
    style.set("algn", "l")
    style.find(qn("a:defRPr")).set("sz", "3200")
    style.find(qn("a:defRPr")).set("b", "1")
    return deck


def _plain(frame):
    """Text starts exactly in the corner of its box."""
    from pptx.enum.text import MSO_ANCHOR
    frame.word_wrap, frame.vertical_anchor = True, MSO_ANCHOR.TOP
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0


def write_pptx(slides, file: Path, color):
    import matplotlib
    from matplotlib.figure import Figure
    from pptx.enum.dml import MSO_THEME_COLOR
    from pptx.enum.shapes import MSO_CONNECTOR
    from pptx.oxml.ns import qn
    from pptx.util import Pt

    px = _px
    themed = {"ink": MSO_THEME_COLOR.TEXT_1, "gray": MSO_THEME_COLOR.TEXT_2, "breath": MSO_THEME_COLOR.ACCENT_1,
              "axis": MSO_THEME_COLOR.ACCENT_5, "line": MSO_THEME_COLOR.ACCENT_6}
    deck = _empty_deck(color)
    about = deck.core_properties
    about.title, about.author, about.last_modified_by = slides[0].title, AUTHOR, AUTHOR
    for slide in slides:
        sheet = deck.slides.add_slide(deck.slide_layouts.get_by_name("Title Only"))
        for kind, x, y, width, item in slide.items:
            if kind == "chart":
                height, image = item["height"], io.BytesIO()
                with matplotlib.rc_context(_style()):
                    fig = Figure(figsize=(width / 144, height / 144), dpi=288, facecolor="none")
                    _add_chart(fig, 0, 0, width, height, width, height, item, color)
                    fig.savefig(image, format="png", transparent=True)
                picture = sheet.shapes.add_picture(image, px(x), px(y), px(width), px(height))
                picture._element.nvPicPr.cNvPr.set("descr", item["alt"])
            elif kind == "line":
                line = sheet.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(x), px(y), px(x + width), px(y))
                line.line.color.theme_color, line.line.width = themed[item["color"]], Pt(1)
                line._element.remove(line._element.find(qn("p:style")))                # it brings a shadow
            elif kind == "title" and item["size"] == 64:
                sheet.shapes.title.text_frame.text = item["text"]                      # place and look come from the master
            else:
                size = item["size"]
                box = sheet.shapes.title if kind == "title" else sheet.shapes.add_textbox(px(x), px(y), px(width), px(size))
                lines = len(_wrap(item["text"], width, size, item["bold"], _font()))
                box.left, box.top, box.width, box.height = px(x), px(y), px(width), px(LINE * size * lines)
                _plain(box.text_frame)
                box.text_frame.text = item["text"]
                font = box.text_frame.paragraphs[0].runs[0].font
                font.size, font.bold, font.color.theme_color = Pt(size / 2), item["bold"], themed[item["color"]]
    deck.save(file)


def changed_by_hand(file: Path) -> bool:
    """PowerPoint and LibreOffice note who saved a presentation last."""
    from pptx import Presentation
    try:
        return Presentation(file).core_properties.last_modified_by not in (AUTHOR, "Tiefschlaf")     # the old name of the project
    except Exception:                                    # damaged, or something else with this name
        return True
