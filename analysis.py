"""Prints signal stats and saves a heatmap + histogram to analysis_output/."""

import sys
from pathlib import Path

import numpy as np
import matplotlib

# Non-GUI backend so it runs headless on the Pi
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.image import imread  # noqa: E402
from scipy.interpolate import griddata  # noqa: E402

import db  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent
FLOORPLAN = BASE_DIR / "static" / "floorplan.png"
OUTPUT_DIR = BASE_DIR / "analysis_output"

# Fixed color scale (matches rssiToValue() in index.html) so a small spread
# in readings isn't stretched across the full color range.
RSSI_WEAK = -90
RSSI_STRONG = -30


def load_points():
    db.init_db()
    points = db.all_measurements()

    if not points:
        print("The database is empty — take some measurements in the app first.")
        sys.exit(1)

    return points


def print_summary(points):
    rssi_values = [p["rssi"] for p in points]

    print(f"Total measurements: {len(points)}")
    print(f"Strongest signal:   {max(rssi_values)} dBm")
    print(f"Weakest signal:     {min(rssi_values)} dBm")
    print(f"Average signal:     {np.mean(rssi_values):.1f} dBm")
    print(f"Median signal:      {np.median(rssi_values):.1f} dBm")
    print(f"Std deviation:      {np.std(rssi_values):.1f} dB")

    best = max(points, key=lambda p: p["rssi"])
    worst = min(points, key=lambda p: p["rssi"])
    print(f"\nBest spot measured:  (x={best['x']:.2f}, y={best['y']:.2f}) -> {best['rssi']} dBm")
    print(f"Worst spot measured: (x={worst['x']:.2f}, y={worst['y']:.2f}) -> {worst['rssi']} dBm")

    print("\nPer room (weakest first):")
    for r in db.room_stats():
        print(f"  {r['room']:<16} {r['readings']:>3} readings  "
              f"avg {r['avg_rssi']:>6} dBm  best {r['best']}  worst {r['worst']}")


def plot_heatmap_overlay(points, output_path):
    img = imread(FLOORPLAN)
    h, w = img.shape[0], img.shape[1]

    xs = np.array([p["x"] * w for p in points])
    ys = np.array([p["y"] * h for p in points])
    rssi = np.array([p["rssi"] for p in points], dtype=float)

    grid_x, grid_y = np.mgrid[0:w:200j, 0:h:200j]

    # Linear interpolation needs at least a triangle of non-collinear points
    # (fails for e.g. a single hallway); fall back to nearest-neighbour.
    try:
        if len(points) < 4:
            raise ValueError("too few points for linear interpolation")
        grid_z = griddata((xs, ys), rssi, (grid_x, grid_y), method="linear")
    except Exception:
        grid_z = griddata((xs, ys), rssi, (grid_x, grid_y), method="nearest")

    # Linear leaves NaNs outside the convex hull of the points; fill those
    # with the nearest reading instead of leaving gaps.
    if np.isnan(grid_z).any():
        nearest = griddata((xs, ys), rssi, (grid_x, grid_y), method="nearest")
        grid_z = np.where(np.isnan(grid_z), nearest, grid_z)

    fig, ax = plt.subplots(figsize=(8, 8 * h / w))
    ax.imshow(img, extent=(0, w, h, 0))
    heat = ax.imshow(
        grid_z.T,
        extent=(0, w, h, 0),
        cmap="RdYlGn",
        alpha=0.5,
        vmin=RSSI_WEAK,
        vmax=RSSI_STRONG,
    )
    ax.scatter(xs, ys, c="white", edgecolors="black", s=40, zorder=5)
    for p, x, y in zip(points, xs, ys):
        ax.annotate(
            f"{p['rssi']}",
            (x, y),
            textcoords="offset points",
            xytext=(4, 4),
            fontsize=8,
            color="black",
        )

    ax.set_title("WiFi Signal Strength Heatmap")
    ax.axis("off")
    # Colorbar from an opaque copy of the scale; taking it from the 50 %
    # transparent overlay would wash its colors out.
    scale = plt.cm.ScalarMappable(norm=heat.norm, cmap=heat.cmap)
    fig.colorbar(scale, ax=ax, label="RSSI (dBm)")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"\nHeatmap image saved to {output_path}")


def plot_histogram(points, output_path):
    rssi = [p["rssi"] for p in points]
    n_bins = min(10, len(set(rssi))) or 1

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(rssi, bins=n_bins, color="#4fc3f7", edgecolor="black")
    ax.set_xlabel("RSSI (dBm)")
    ax.set_ylabel("Number of measurements")
    ax.set_title("Distribution of Measured Signal Strength")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    print(f"Histogram saved to {output_path}")


def main():
    points = load_points()
    OUTPUT_DIR.mkdir(exist_ok=True)

    print_summary(points)
    plot_heatmap_overlay(points, OUTPUT_DIR / "heatmap.png")
    plot_histogram(points, OUTPUT_DIR / "histogram.png")


if __name__ == "__main__":
    main()
