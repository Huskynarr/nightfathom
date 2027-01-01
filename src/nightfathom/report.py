"""Nightly report as an image."""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from nightfathom.i18n import _, date, number, percent
from nightfathom.storage import runs
from nightfathom.themes import active

def duration(minutes: float) -> str:
    minutes = int(round(minutes))
    return _("{h} h {m:02d} min", h=minutes // 60, m=minutes % 60) if minutes >= 60 else _("{m} min", m=minutes)


def draw(file, result, t0, status, moving_s, rate, variation, smoothed, distance, hits, area, watch_stages=None):
    import matplotlib
    import matplotlib.dates as mdates
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch, Rectangle
    from matplotlib.ticker import MaxNLocator

    theme, color = active()
    contrast = theme.startswith("contrast")              # there, areas also get an outline
    colors = {"c": color["calm"], "r": color["restless"], "-": color["empty"]}
    outline = {"edgecolor": color["axis"] if contrast else "none", "lw": 0.8}
    veil = {"facecolor": matplotlib.colors.to_rgba(color["dream"], {"light": 0.18}.get(theme, 0.32)),
            "edgecolor": color["dream"] if contrast else "none", "lw": 1.5 if contrast else 0}
    style = {"font.family": "DejaVu Sans", "font.size": 10, "text.color": color["ink"], "axes.labelcolor": color["gray"],
             "xtick.color": color["gray"], "ytick.color": color["gray"], "axes.edgecolor": color["axis"],
             "axes.facecolor": color["background"]}
    with matplotlib.rc_context(style):
        n, step = len(status), result["segment_s"]
        began = datetime.fromisoformat(result["start"]).replace(tzinfo=None)
        times = [began + timedelta(seconds=i * step) for i in range(n + 1)]
        as_x = lambda text: mdates.date2num(datetime.fromisoformat(text).replace(tzinfo=None))
        fig = Figure(figsize=(13, 9.4), dpi=130, facecolor=color["background"])
        layout = fig.add_gridspec(5, 2, width_ratios=[3.6, 1], height_ratios=[0.75, 0.28, 1, 1.25, 1.15],
                                  left=0.06, right=0.97, top=0.9, bottom=0.06, hspace=0.52, wspace=0.1)
        fig.text(0.06, 0.945, _("Night of {date}, {start} to {end}", date=date(times[0]), start=f"{times[0]:%H:%M}",
                                end=f"{times[-1]:%H:%M}"), fontsize=17, weight="bold")
        pauses = result["pauses"]
        longest = f" ({_('up to {seconds} s', seconds=number(max(p['seconds'] for p in pauses), 0))})" if pauses else ""
        figures = [
            (_("In bed"), duration(result["in_bed_min"])),
            (_("Calm"), percent(result["calm_percent"])),
            (_("Larger movements"), str(result["movements"])),
            (_("Breaths per minute"), number(result["breathing"]["median"])),
            (_("Breathing pauses (10 s+)"), f"{len(pauses)}{longest}"),
        ]
        head = fig.add_subplot(layout[0, :])
        head.set_axis_off()
        for left, (name, value) in zip((0, 0.18, 0.36, 0.57, 0.79), figures):
            head.text(left, 0.85, name, color=color["gray"], fontsize=10.5, transform=head.transAxes)
            head.text(left, 0.3, value, fontsize=16, weight="bold", transform=head.transAxes)

        x = mdates.date2num(times)
        middle, width = (x[:-1] + x[1:]) / 2, np.diff(x)
        strip = fig.add_subplot(layout[1, 0])
        for kind in colors:
            for a, b in runs(status == kind):
                strip.axvspan(x[a], x[b], color=colors[kind], lw=1 if kind == "r" else 0, zorder=3 if kind == "r" else 1)
        strip.set_yticks([])
        names = {"c": _("calm"), "r": _("restless"), "-": _("empty or no data")}
        strip.legend(handles=[Patch(facecolor=colors[kind], label=names[kind], **outline) for kind in colors], ncols=3, frameon=False,
                     loc="lower left", bbox_to_anchor=(-0.008, 1.0), handlelength=1, handleheight=1, fontsize=9.5)

        axes = [strip]
        for row, title in ((2, _("Movement (seconds per 30 s)")),
                           (3, _("Breaths per minute, triangles: breathing pauses of 10 s or more") if pauses else _("Breaths per minute")),
                           (4, _("Variation of breath intervals in %"))):
            ax = fig.add_subplot(layout[row, 0], sharex=strip)
            ax.set_title(title, loc="left", fontsize=11, color=color["ink"])
            ax.grid(axis="y", color=color["line"], lw=0.4 if contrast else 0.8)
            ax.set_axisbelow(True)
            axes.append(ax)
        axes[1].bar(middle, moving_s, width=width, color=color["restless"], edgecolor=color["restless"], lw=0.6)
        axes[1].set_ylim(0, 30)
        short = lambda y: np.array([np.nanmedian(y[max(0, i - 5):i + 6]) if np.isfinite(y[i]) else np.nan for i in range(n)])
        axes[2].plot(middle, rate, ".", ms=2.5, color=color["dots"])
        axes[2].plot(middle, short(rate), color=color["breath"], lw=2, solid_capstyle="round")
        if np.isfinite(rate).any():
            low, high = np.nanpercentile(rate, [1, 99])
            axes[2].set_ylim(max(0, low - 3), high + 3)
            axes[2].plot([as_x(p["time"]) for p in pauses], [high + 2] * len(pauses), "v", ms=8, color=color["ink"])
        axes[2].yaxis.set_major_locator(MaxNLocator(5, integer=True))
        for dream in result["dreams"]:
            axes[3].axvspan(as_x(dream["start"]), as_x(dream["end"]), **veil)
        handles = [Patch(label=_("likely REM sleep"), **veil)]
        if watch_stages:
            for stage in watch_stages:
                if stage["stage"] == "rem":
                    a, b = (mdates.date2num(began + timedelta(seconds=stage[q] - t0)) for q in ("start", "end"))
                    axes[3].plot([a, b], [48, 48], color=color["dream"], lw=5, solid_capstyle="butt")
            handles.append(Patch(color=color["dream"], label=_("REM sleep according to the watch")))
        axes[3].legend(handles=handles, ncols=2, frameon=False, loc="lower right", bbox_to_anchor=(1.005, 0.98),
                       handlelength=1, handleheight=1, fontsize=9.5)
        axes[3].plot(middle, variation, ".", ms=2.5, color=color["dots"])
        axes[3].plot(middle, smoothed, color=color["breath"], lw=2, solid_capstyle="round")
        axes[3].set_ylim(0, 50)
        for ax in axes:
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(length=0)
            ax.set_xlim(x[0], x[-1])
            ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=2, maxticks=12))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
            ax.tick_params(labelbottom=ax is axes[-1])
        strip.spines[:].set_visible(contrast)

        card = fig.add_subplot(layout[2:4, 1])
        card.imshow(np.ma.masked_equal(distance, 0), cmap=LinearSegmentedColormap.from_list("g", [color["near"], color["far"]]))
        heat = LinearSegmentedColormap.from_list("b", color["heat"])
        surface = card.imshow(np.ma.masked_less(hits * 100, 10), cmap=heat, vmin=0, vmax=100)
        card.set_title(_("Where breathing was visible"), loc="left", fontsize=11, color=color["ink"])
        c0, r0, c1, r1 = area
        card.add_patch(Rectangle((c0 - 0.5, r0 - 0.5), c1 - c0, r1 - r0, fill=False, ec=color["ink"], lw=1.2, clip_on=False))
        card.set_xlabel(_("Column (frame = evaluated area)"))
        card.set_ylabel(_("Row"))
        card.spines[:].set_color(color["line"])
        card.tick_params(length=0)
        bar = fig.colorbar(surface, ax=card, orientation="horizontal", fraction=0.04, pad=0.13)
        bar.set_label(_("% of segments with a breathing signal"))
        bar.outline.set_visible(False)
        bar.ax.tick_params(length=0)
        fig.savefig(file)
