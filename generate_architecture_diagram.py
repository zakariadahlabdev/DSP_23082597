from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

BASE_DIR = Path(__file__).resolve().parent
OUT_FILE = BASE_DIR / "database_schema_diagram.png"


BG         = "#ffffff"
BOX_FACE   = "#ffffff"
BOX_EDGE   = "#000000"
HEADER_CLR = "#eeeeee"
ROW_DIV    = "#cccccc"
ARROW_C    = "#444444"
TITLE_C    = "#000000"
BODY_C     = "#222222"
LABEL_C    = "#555555"
CAPTION_C  = "#777777"

ROW_H   = 0.052
HEAD_H  = 0.072



def table(ax, x, y, w, title, fields):
    """
    Draw a database table.
    Height is computed automatically from the number of fields.
    Returns the total height so callers can compute midpoints.
    """
    h = HEAD_H + len(fields) * ROW_H + 0.018

    # Outer box
    ax.add_patch(mpatches.FancyBboxPatch(
        (x, y), w, h,
        boxstyle="square,pad=0",
        linewidth=0.8, edgecolor=BOX_EDGE, facecolor=BOX_FACE, zorder=2,
    ))

    # Header fill
    ax.add_patch(mpatches.FancyBboxPatch(
        (x, y + h - HEAD_H), w, HEAD_H,
        boxstyle="square,pad=0",
        linewidth=0.8, edgecolor=BOX_EDGE, facecolor=HEADER_CLR, zorder=3,
    ))
    ax.text(
        x + w / 2, y + h - HEAD_H / 2, title,
        ha="center", va="center",
        fontsize=9, fontweight="bold", color=TITLE_C, zorder=4
    )

    # Field rows
    for i, field in enumerate(fields):
        row_y = y + h - HEAD_H - (i + 1) * ROW_H
        ax.plot(
            [x, x + w], [row_y + ROW_H, row_y + ROW_H],
            color=ROW_DIV, linewidth=0.4, zorder=3
        )
        ax.text(
            x + 0.012, row_y + ROW_H / 2, field,
            ha="left", va="center",
            fontsize=8, color=BODY_C, zorder=4
        )

    return h


def h_arrow(ax, x1, y, x2, label="", label_dy=0.016):
    """
    Straight horizontal arrow at one y level.
    """
    ax.annotate(
        "", xy=(x2, y), xytext=(x1, y),
        arrowprops=dict(
            arrowstyle="-|>",
            color=ARROW_C,
            lw=0.8,
            mutation_scale=7
        ),
        zorder=5
    )
    if label:
        ax.text(
            (x1 + x2) / 2, y + label_dy, label,
            ha="center", va="center", fontsize=7, color=LABEL_C
        )


def elbow_arrow(ax, x1, y1, x2, y2, y_bend, label="", label_dy=0.014):
    """
    Elbow connector:
    start (x1, y1) → up/down to y_bend → across to x2 → up/down to (x2, y2)
    Final segment has arrow head.
    """
    ax.plot([x1, x1], [y1, y_bend], color=ARROW_C, linewidth=0.8, zorder=5)
    ax.plot([x1, x2], [y_bend, y_bend], color=ARROW_C, linewidth=0.8, zorder=5)
    ax.annotate(
        "", xy=(x2, y2), xytext=(x2, y_bend),
        arrowprops=dict(
            arrowstyle="-|>",
            color=ARROW_C,
            lw=0.8,
            mutation_scale=7
        ),
        zorder=5
    )
    if label:
        ax.text(
            (x1 + x2) / 2, y_bend + label_dy, label,
            ha="center", va="center", fontsize=7, color=LABEL_C
        )


def row_y(table_y, table_h, row_index):
    """
    Y centre of a specific field row (0-indexed from top).
    """
    return table_y + table_h - HEAD_H - (row_index + 0.5) * ROW_H



fig, ax = plt.subplots(figsize=(14, 8))
fig.patch.set_facecolor(BG)
ax.set_facecolor(BG)
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")


ax.text(
    0.5, 0.960, "Database schema",
    ha="center", va="center",
    fontsize=13, fontweight="bold", color=TITLE_C
)
ax.text(
    0.5, 0.925, "Session-based telemetry and alert storage",
    ha="center", va="center",
    fontsize=8.5, color=BODY_C
)


TW = 0.22
TX = 0.060
GAP = 0.045
TY = 0.260

sessions_fields = [
    "id (PK)",
    "source",
    "mode",
    "started_at",
    "ended_at",
    "status",
]

telemetry_fields = [
    "id (PK)",
    "session_id (FK)",
    "timestamp",
    "speed_kph",
    "rpm",
    "coolant_c",
]

alerts_fields = [
    "id (PK)",
    "session_id (FK)",
    "telemetry_id (FK)",
    "timestamp",
    "message",
    "severity",
    "category",
]

x_sess = TX
x_tel  = x_sess + TW + GAP
x_alrt = x_tel + TW + GAP

h_sess = table(ax, x_sess, TY, TW, "sessions", sessions_fields)
h_tel  = table(ax, x_tel,  TY, TW, "telemetry", telemetry_fields)
h_alrt = table(ax, x_alrt, TY, TW, "alerts", alerts_fields)


y_sess_id  = row_y(TY, h_sess, 0)
y_tel_id   = row_y(TY, h_tel, 0)
y_tel_fk   = row_y(TY, h_tel, 1)
y_alrt_sfk = row_y(TY, h_alrt, 1)
y_alrt_tfk = row_y(TY, h_alrt, 2)


h_arrow(
    ax,
    x_sess + TW, y_tel_fk,
    x_tel,       label="1 : many"
)


y_bend = TY + max(h_sess, h_tel, h_alrt) + 0.065
elbow_arrow(
    ax,
    x1=x_sess + TW / 2,
    y1=TY + h_sess,
    x2=x_alrt + TW / 2,
    y2=TY + h_alrt,
    y_bend=y_bend,
    label="sessions.id → alerts.session_id   (1 : many)"
)


h_arrow(
    ax,
    x_tel + TW, y_alrt_tfk,
    x_alrt,     label="1 : many"
)


ax.text(
    (x_sess + TW + x_tel) / 2, y_tel_fk - 0.035,
    "sessions.id → telemetry.session_id",
    fontsize=7, color=LABEL_C, ha="center"
)
ax.text(
    (x_tel + TW + x_alrt) / 2, y_alrt_tfk - 0.035,
    "telemetry.id → alerts.telemetry_id",
    fontsize=7, color=LABEL_C, ha="center"
)


ax.text(
    0.5, 0.065,
    "Figure 3. Database schema used for session-based telemetry and alert storage.",
    ha="center", va="center",
    fontsize=7.5, style="italic", color=CAPTION_C
)


plt.tight_layout(pad=0)
plt.savefig(OUT_FILE, dpi=220, bbox_inches="tight", facecolor=BG)
print(f"Saved -> {OUT_FILE}")