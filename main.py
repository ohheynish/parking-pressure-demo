import marimo

__generated_with = "0.23.2"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _():
    import marimo as mo
    import geopandas as gpd
    import pandas as pd
    import numpy as np
    import matplotlib.pyplot as plt
    from rasterio.transform import from_origin
    from rasterio.features import rasterize
    from scipy import ndimage as ndi
    import json
    from urllib.request import urlopen

    return from_origin, gpd, json, mo, ndi, np, pd, plt, rasterize, urlopen

@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Parking Pressure Playground

    This demo estimates **parking pressure** for a single 500 m grid cell by combining:

    1. **Demand**: how much parking area is implied by detected cars
    2. **Supply**: how much area could plausibly be used for parking
    3. **Uncertainty**: how sensitive both quantities are to reasonable assumptions

    ---

    ## 1. Demand

    We begin with the number of detected cars in the cell, denoted by

    \[
    N_{\mathrm{det}}.
    \]

    A detector output is not necessarily the true number of parked cars.
    Some cars may be missed, while others may be falsely detected.
    To account for this, we introduce a **detection correction factor**

    \[
    c^{(p)} > 0,
    \]

    where \(p\) indexes the correction-factor scenario.

    - \(c^{(p)} = 1\): trust the detector output directly
    - \(c^{(p)} > 1\): assume the detector underestimates the true count
    - \(c^{(p)} < 1\): assume the detector overestimates the true count

    Next, a parked car does not only occupy its physical footprint.
    It also requires a surrounding functional space.
    We represent this by an **effective area per car**

    \[
    a_c^{(q)} > 0,
    \]

    where \(q\) indexes the effective-area scenario.

    The resulting demand area is therefore

    \[
    D^{(p,q)} = N_{\mathrm{det}} \, c^{(p)} \, a_c^{(q)}.
    \]

    Thus, \(D^{(p,q)}\) is the implied parking-area demand under demand scenario \((p,q)\).

    ---

    ## 2. Supply

    The denominator represents the amount of space in the cell that could plausibly be used for parking.

    We derive this from local spatial layers:

    - buildings
    - roads
    - vegetation
    - water

    These layers are used to construct a binary **potential parking mask**.
    Pixels are retained as plausible parking-related open space if they remain open after excluding buildings, roads, vegetation, and water, and if they are sufficiently close to the road network.

    This depends on two key parameters:

    ### Road buffer
    \[
    b_r
    \]

    This controls how wide the road exclusion mask is.
    A larger value removes more space around roads as part of the road surface itself.

    ### Road keep distance
    \[
    d_r
    \]

    This controls how far from the road a pixel may still be considered plausibly parking-related.
    A larger value keeps more nearby open space.

    For each parameter combination \((b_r, d_r)\), we obtain one estimate of plausible parking-related open area:

    \[
    A^{(s)},
    \]

    where \(s\) indexes the scenario.

    By evaluating multiple plausible combinations of \((b_r, d_r)\), we obtain a **scenario distribution** of possible supply values.


    ---

    ## 3. Parking pressure

    Parking pressure is defined as the ratio of demand to supply under the combined scenario \((p,q,s)\):

    \[
    R^{(p,q,s)} = \frac{D^{(p,q)}}{A^{(s)}}.
    \]

    Interpretation:

    - \(R^{(p,q,s)} < 1\): implied demand is smaller than plausible capacity
    - \(R^{(p,q,s)} \approx 1\): implied demand is close to plausible capacity
    - \(R^{(p,q,s)} > 1\): implied demand exceeds plausible capacity under that combined scenario

    Because both \(D^{(p,q)}\) and \(A^{(s)}\) are uncertain, parking pressure is also uncertain.
    The model therefore evaluates all plausible combinations of \((p,q,s)\), producing a distribution of pressure values.

    ---

    ## 4. Conflict score

    To summarize how often implied demand exceeds plausible capacity, we define the conflict score

    \[
    u = P\!\left(R^{(p,q,s)} > 1\right).
    \]

    In practice, this is estimated as the fraction of all evaluated combined scenarios for which

    \[
    D^{(p,q)} > A^{(s)}.
    \]

    Interpretation:

    - \(u = 0\): no conflict across plausible scenarios
    - \(u \approx 0.5\): conflict in about half of plausible scenarios
    - \(u = 1\): conflict in all plausible scenarios

    Thus, \(u\) measures how often the implied parking demand exceeds the plausible parking-related open area, given the assumptions chosen in the model.

    ---

    ## 5. Why this framework?

    This formulation is useful because it separates three distinct sources of uncertainty:

    1. **Detection uncertainty**
       The true number of parked cars may differ from the detector output.

    2. **Occupancy translation uncertainty**
       A detected car may correspond to different effective space requirements depending on interpretation.

    3. **Spatial capacity uncertainty**
       The amount of area that could plausibly be used for parking depends on spatial assumptions such as road buffering and road proximity.

    Instead of returning a single fixed number, the model therefore produces:

    - a **distribution of demand values**
    - a **distribution of supply values**
    - a **distribution of parking pressure values**
    - a **conflict score** summarizing how often demand exceeds capacity
    """)
    return



@app.cell(hide_code=True)
def _(mo):
    notebook_url = str(mo.notebook_location())
    data_dir = notebook_url.rstrip("/") + "/public/data"

    show_buildings = mo.ui.checkbox(value=True, label="Buildings")
    show_water = mo.ui.checkbox(value=True, label="Water")
    show_vegetation = mo.ui.checkbox(value=True, label="Vegetation")
    show_roads = mo.ui.checkbox(value=True, label="Roads")
    show_cars = mo.ui.checkbox(value=True, label="Cars")

    corr_min = mo.ui.number(value=1.0, start=0.5, stop=3.0, step=0.1, label="Correction factor min")
    corr_max = mo.ui.number(value=1.5, start=0.5, stop=3.0, step=0.1, label="Correction factor max")
    corr_step = mo.ui.number(value=0.25, start=0.05, stop=1.0, step=0.05, label="Correction factor step")

    area_min = mo.ui.number(value=10.0, start=1.0, stop=50.0, step=1.0, label="Effective area/car min (m²)")
    area_max = mo.ui.number(value=20.0, start=1.0, stop=50.0, step=1.0, label="Effective area/car max (m²)")
    area_step = mo.ui.number(value=5.0, start=1.0, stop=20.0, step=1.0, label="Effective area/car step (m²)")

    road_buffer_now = mo.ui.slider(start=1, stop=10, step=1, value=4, label="Current road buffer (m)")
    road_keep_now = mo.ui.slider(start=1, stop=15, step=1, value=5, label="Current road keep distance (m)")

    rb_min = mo.ui.number(value=3, start=0, stop=20, step=1, label="Road buffer min")
    rb_max = mo.ui.number(value=5, start=0, stop=20, step=1, label="Road buffer max")
    rb_step = mo.ui.number(value=1, start=1, stop=10, step=1, label="Road buffer step")

    rk_min = mo.ui.number(value=3, start=0, stop=30, step=1, label="Road keep min")
    rk_max = mo.ui.number(value=8, start=0, stop=30, step=1, label="Road keep max")
    rk_step = mo.ui.number(value=1, start=1, stop=10, step=1, label="Road keep step")
    return (
        area_max,
        area_min,
        area_step,
        corr_max,
        corr_min,
        corr_step,
        data_dir,
        rb_max,
        rb_min,
        rb_step,
        rk_max,
        rk_min,
        rk_step,
        road_buffer_now,
        road_keep_now,
        show_buildings,
        show_cars,
        show_roads,
        show_vegetation,
        show_water,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.vstack(
        [
            mo.md("## Controls"),
            mo.md(
                """
Use the controls below to change the modeling assumptions and immediately see the
maps, scenario tables, and distributions update.

- **Layer view** controls what is shown in the local map.
- **Demand controls** affect the numerator of parking pressure.
- **Denominator controls** affect the plausible parking-area mask and its scenario distribution.
"""
            ),
        ],
        gap=0.5,
    )
    return


@app.cell(hide_code=True)
def _(mo, show_buildings, show_cars, show_roads, show_vegetation, show_water):
    mo.vstack(
        [
            mo.md("### Layer view"),
            mo.md(
                """
    Toggle local layers on and off to inspect the spatial context for this cell.
    """
            ),
            mo.hstack(
                [show_buildings, show_water, show_vegetation, show_roads, show_cars],
                justify="start",
                gap=1,
            ),
        ],
        gap=0.4,
    )
    return


@app.cell(hide_code=True)
def _(layer_fig):
    layer_fig
    return


@app.cell(hide_code=True)
def _(area_max, area_min, area_step, corr_max, corr_min, corr_step, mo):
    mo.vstack(
        [
            mo.md("### Demand scenario controls"),
            mo.md(
                r"""
    Change the demand-side assumptions below.

    These parameters affect

    \[
    D^{(p,q)} = N_{\mathrm{det}} \, c^{(p)} \, a_c^{(q)}.
    \]

    - **Correction factor** adjusts the detected car count to reflect possible under- or over-detection.
    - **Effective area per car** controls how much parking demand area each detected car is assumed to represent.

    The scenario combinations generate the **demand distribution** shown below.
    """
            ),
            mo.hstack([corr_min, corr_max, corr_step], justify="start", gap=1),
            mo.hstack([area_min, area_max, area_step], justify="start", gap=1),
        ],
        gap=0.4,
    )
    return


@app.cell(hide_code=True)
def _(mo, road_buffer_now, road_keep_now):
    mo.vstack(
        [
            mo.md("### Current denominator mask controls"),
            mo.md(
                """
    These sliders control the **single current potential-open mask** shown below.

    - **Road buffer** removes space around roads as road surface.
    - **Road keep distance** keeps only open space sufficiently close to roads.

    Use these to inspect how one specific parameter setting changes the current mask and current area.
    """
            ),
            mo.hstack([road_buffer_now, road_keep_now], justify="start", gap=2),
        ],
        gap=0.4,
    )
    return


@app.cell(hide_code=True)
def _(mask_fig):
    mask_fig
    return


@app.cell(hide_code=True)
def _(mo, rb_max, rb_min, rb_step, rk_max, rk_min, rk_step):
    mo.vstack(
        [
            mo.md("### Denominator scenario controls"),
            mo.md(
                r"""
    These controls define the range of spatial scenarios used to build the supply distribution

    \[
    A^{(s)}.
    \]

    All combinations of road buffer and road keep distance are evaluated, producing the
    **potential open area distribution** shown below.
    """
            ),
            mo.hstack([rb_min, rb_max, rb_step], justify="start", gap=1),
            mo.hstack([rk_min, rk_max, rk_step], justify="start", gap=1),
        ],
        gap=0.4,
    )
    return


@app.cell(hide_code=True)
def _(
    area_max,
    area_min,
    area_step,
    corr_max,
    corr_min,
    corr_step,
    data_dir,
    from_origin,
    gpd,
    json,
    mo,
    ndi,
    np,
    pd,
    plt,
    rasterize,
    rb_max,
    rb_min,
    rb_step,
    rk_max,
    rk_min,
    rk_step,
    road_buffer_now,
    road_keep_now,
    show_buildings,
    show_cars,
    show_roads,
    show_vegetation,
    show_water,
    urlopen,
):
    def load_geojson(url: str, crs="EPSG:3857"):
        with urlopen(url) as f:
            raw = f.read()
        data = json.loads(raw.decode("utf-8"))

        features = data.get("features", [])

        # non-empty case
        if len(features) > 0:
            gdf = gpd.GeoDataFrame.from_features(features)
            if "geometry" not in gdf.columns:
                gdf = gpd.GeoDataFrame(gdf, geometry=[])
            else:
                gdf = gdf.set_geometry("geometry")
            gdf = gdf.set_crs(crs, allow_override=True)
            return gdf

        # empty case
        return gpd.GeoDataFrame({"geometry": []}, geometry="geometry", crs=crs)

    cell_gdf = load_geojson(f"{data_dir}/cell_33083.geojson")
    buildings_gdf = load_geojson(f"{data_dir}/buildings.geojson")
    water_gdf = load_geojson(f"{data_dir}/water.geojson")
    vegetation_gdf = load_geojson(f"{data_dir}/vegetation.geojson")
    roads_gdf = load_geojson(f"{data_dir}/roads_lines.geojson")
    cars_gdf = load_geojson(f"{data_dir}/cars.geojson")

    target_crs = cell_gdf.crs
    if buildings_gdf.crs != target_crs:
        buildings_gdf = buildings_gdf.to_crs(target_crs)
    if water_gdf.crs != target_crs:
        water_gdf = water_gdf.to_crs(target_crs)
    if vegetation_gdf.crs != target_crs:
        vegetation_gdf = vegetation_gdf.to_crs(target_crs)
    if roads_gdf.crs != target_crs:
        roads_gdf = roads_gdf.to_crs(target_crs)
    if cars_gdf.crs != target_crs:
        cars_gdf = cars_gdf.to_crs(target_crs)

    def rasterize_binary(gdf, out_shape, transform):
        if len(gdf) == 0:
            return np.zeros(out_shape, dtype=np.uint8)
        shapes = ((geom, 1) for geom in gdf.geometry if geom is not None and not geom.is_empty)
        return rasterize(shapes=shapes, out_shape=out_shape, transform=transform, fill=0, dtype="uint8")

    def build_local_canvas(cell_gdf, context_m=25.0, pixel_size=1.0):
        cell_geom = cell_gdf.geometry.iloc[0]
        context_geom = cell_geom.buffer(context_m)
        minx, miny, maxx, maxy = context_geom.bounds
        width = int(np.ceil((maxx - minx) / pixel_size))
        height = int(np.ceil((maxy - miny) / pixel_size))
        transform = from_origin(minx, maxy, pixel_size, pixel_size)
        return {
            "cell_geom": cell_geom,
            "bounds": (minx, miny, maxx, maxy),
            "width": width,
            "height": height,
            "transform": transform,
        }

    # ---------- context plot ----------
    layer_fig, layer_ax = plt.subplots(figsize=(7.5, 7.5))
    minx, miny, maxx, maxy = cell_gdf.total_bounds
    pad = 30
    layer_ax.set_xlim(minx - pad, maxx + pad)
    layer_ax.set_ylim(miny - pad, maxy + pad)
    if show_vegetation.value and len(vegetation_gdf) > 0:
        vegetation_gdf.plot(ax=layer_ax, linewidth=0.3, color="olive")
    if show_water.value and len(water_gdf) > 0:
        water_gdf.plot(ax=layer_ax, linewidth=0.3, color="lightskyblue")
    if show_buildings.value and len(buildings_gdf) > 0:
        buildings_gdf.plot(ax=layer_ax, linewidth=0.3, color="grey")
    if show_roads.value and len(roads_gdf) > 0:
        roads_gdf.plot(ax=layer_ax, linewidth=1.0, color="red")
    cell_gdf.boundary.plot(ax=layer_ax, linewidth=2.0, color="black")
    if show_cars.value and len(cars_gdf) > 0:
        cars_gdf.plot(ax=layer_ax, markersize=12, color="blue")
    layer_ax.set_title("Cell 33083 and local layers")
    layer_ax.set_aspect("equal")
    layer_ax.set_xticks([])
    layer_ax.set_yticks([])
    plt.tight_layout()

    # ---------- summaries ----------
    # layer_summary_md = mo.md(
    #     f"""
    # ## Loaded layers

    # - Cell rows: **{len(cell_gdf)}**
    # - Buildings: **{len(buildings_gdf)}**
    # - Water polygons: **{len(water_gdf)}**
    # - Vegetation polygons: **{len(vegetation_gdf)}**
    # - Road lines: **{len(roads_gdf)}**
    # - Detected cars: **{len(cars_gdf)}**
    # """
    # )

    # ---------- demand scenarios ----------
    n_detected = len(cars_gdf)
    corr_lo, corr_hi = sorted([corr_min.value, corr_max.value])
    area_lo, area_hi = sorted([area_min.value, area_max.value])
    corr_values = np.arange(corr_lo, corr_hi + 0.5 * corr_step.value, corr_step.value, dtype=float)
    area_values = np.arange(area_lo, area_hi + 0.5 * area_step.value, area_step.value, dtype=float)

    demand_rows = []
    for c in corr_values:
        for a_c in area_values:
            demand_rows.append({
                "n_detected": n_detected,
                "correction_factor": float(c),
                "effective_area_per_car_m2": float(a_c),
                "demand_area_m2": float(n_detected * c * a_c),
            })
    demand_df = pd.DataFrame(demand_rows)
    demand_vals = demand_df["demand_area_m2"].to_numpy(dtype=float)

    demand_fig, demand_ax = plt.subplots(figsize=(7.5, 4.5))
    demand_unique, demand_counts = np.unique(demand_vals, return_counts=True)
    demand_width = 0.7 * np.diff(demand_unique).min() if len(demand_unique) > 1 else 1.0
    demand_ax.bar(demand_unique, demand_counts, width=demand_width, alpha=0.85, edgecolor="black")
    demand_mean = float(np.mean(demand_vals))
    demand_med = float(np.median(demand_vals))
    demand_ax.axvline(demand_mean, linestyle="--", linewidth=2, label=f"Mean = {demand_mean:.1f}")
    demand_ax.axvline(demand_med, linestyle=":", linewidth=2, label=f"Median = {demand_med:.1f}")
    demand_ax.set_title("Demand-area scenario distribution")
    demand_ax.set_xlabel("Demand area (m²)")
    demand_ax.set_ylabel("Number of scenarios")
    demand_ax.grid(axis="y", alpha=0.3)
    demand_ax.legend()
    plt.tight_layout()

    demand_summary_md = mo.md(
        f"""
    ## Numerator: effective parking demand area

    Current detected cars in this cell: **{n_detected}**

    \[
    D = N_{{det}} \cdot c \cdot a_c
    \]

    - Number of scenarios: **{len(demand_df)}**
    - Mean demand area: **{np.mean(demand_vals):.2f} m²**
    - Median demand area: **{np.median(demand_vals):.2f} m²**
    - Min / Max: **{np.min(demand_vals):.2f} / {np.max(demand_vals):.2f} m²**
    - P10 / P90: **{np.percentile(demand_vals, 10):.2f} / {np.percentile(demand_vals, 90):.2f} m²**
    """
    )

    # ---------- denominator current mask ----------
    canvas = build_local_canvas(cell_gdf)
    out_shape = (canvas["height"], canvas["width"])
    transform = canvas["transform"]

    roads_buf_now = roads_gdf.copy()
    roads_buf_now["geometry"] = roads_buf_now.geometry.buffer(float(road_buffer_now.value))
    roads_buf_now = roads_buf_now[roads_buf_now.geometry.notnull() & ~roads_buf_now.geometry.is_empty].copy()

    b_mask = rasterize_binary(buildings_gdf, out_shape, transform).astype(bool)
    w_mask = rasterize_binary(water_gdf, out_shape, transform).astype(bool)
    v_mask = rasterize_binary(vegetation_gdf, out_shape, transform).astype(bool)
    r_mask = rasterize_binary(roads_buf_now, out_shape, transform).astype(bool)
    cell_mask = rasterize_binary(cell_gdf, out_shape, transform).astype(bool)

    excluded = b_mask | w_mask | v_mask | r_mask
    open_raw = ~excluded
    road_near = ndi.binary_dilation(
        r_mask,
        structure=np.ones((2 * int(road_keep_now.value) + 1, 2 * int(road_keep_now.value) + 1), dtype=bool),
    )
    potential_mask = (open_raw & road_near)
    potential_area_now = float((potential_mask & cell_mask).sum())

    mask_fig, mask_ax = plt.subplots(figsize=(7, 7))
    mask_ax.imshow(potential_mask.astype(np.uint8), interpolation="nearest")
    mask_ax.contour(cell_mask.astype(int), levels=[0.5], linewidths=1.5, colors="white")
    mask_ax.set_title("Current potential-open mask")
    mask_ax.set_xticks([])
    mask_ax.set_yticks([])
    plt.tight_layout()

    # ---------- denominator scenarios ----------
    rb_lo, rb_hi = sorted([rb_min.value, rb_max.value])
    rk_lo, rk_hi = sorted([rk_min.value, rk_max.value])
    rb_vals = np.arange(rb_lo, rb_hi + 0.5 * rb_step.value, rb_step.value, dtype=float)
    rk_vals = np.arange(rk_lo, rk_hi + 0.5 * rk_step.value, rk_step.value, dtype=float)

    denom_rows = []
    base_b_mask = b_mask
    base_w_mask = w_mask
    base_v_mask = v_mask

    for rb in rb_vals:
        roads_buf = roads_gdf.copy()
        roads_buf["geometry"] = roads_buf.geometry.buffer(float(rb))
        roads_buf = roads_buf[roads_buf.geometry.notnull() & ~roads_buf.geometry.is_empty].copy()
        r_mask_s = rasterize_binary(roads_buf, out_shape, transform).astype(bool)
        excluded_s = base_b_mask | base_w_mask | base_v_mask | r_mask_s
        open_raw_s = ~excluded_s

        for rk in rk_vals:
            road_near_s = ndi.binary_dilation(
                r_mask_s,
                structure=np.ones((2 * int(rk) + 1, 2 * int(rk) + 1), dtype=bool),
            )
            potential_mask_s = open_raw_s & road_near_s
            area_m2 = float((potential_mask_s & cell_mask).sum())
            denom_rows.append({
                "road_buffer_m": float(rb),
                "road_keep_distance_m": float(rk),
                "potential_open_area_m2": area_m2,
            })

    denom_df = pd.DataFrame(denom_rows)
    denom_vals = denom_df["potential_open_area_m2"].to_numpy(dtype=float)

    denom_fig, denom_ax = plt.subplots(figsize=(7.5, 4.5))
    denom_unique, denom_counts = np.unique(denom_vals, return_counts=True)
    denom_width = 0.7 * np.diff(denom_unique).min() if len(denom_unique) > 1 else 1.0
    denom_ax.bar(denom_unique, denom_counts, width=denom_width, alpha=0.85, edgecolor="black")
    denom_mean = float(np.mean(denom_vals))
    denom_med = float(np.median(denom_vals))
    denom_ax.axvline(denom_mean, linestyle="--", linewidth=2, label=f"Mean = {denom_mean:.1f}")
    denom_ax.axvline(denom_med, linestyle=":", linewidth=2, label=f"Median = {denom_med:.1f}")
    denom_ax.set_title("Potential-open-area scenario distribution")
    denom_ax.set_xlabel("Potential open area (m²)")
    denom_ax.set_ylabel("Number of scenarios")
    denom_ax.grid(axis="y", alpha=0.3)
    denom_ax.legend()
    plt.tight_layout()

    denom_summary_md = mo.md(
        f"""
    ## Denominator: potential open area

    Current parameter choice:
    - Road buffer: **{road_buffer_now.value} m**
    - Road keep distance: **{road_keep_now.value} m**
    - Current potential open area inside the cell: **{potential_area_now:.1f} m²**

    Scenario distribution:
    - Number of scenarios: **{len(denom_df)}**
    - Mean area: **{np.mean(denom_vals):.2f} m²**
    - Median area: **{np.median(denom_vals):.2f} m²**
    - Min / Max: **{np.min(denom_vals):.2f} / {np.max(denom_vals):.2f} m²**
    - P10 / P90: **{np.percentile(denom_vals, 10):.2f} / {np.percentile(denom_vals, 90):.2f} m²**
    """
    )

    # ---------- pressure ----------
    demand_tmp = demand_df.copy()
    denom_tmp = denom_df.copy()
    demand_tmp["_join_key"] = 1
    denom_tmp["_join_key"] = 1
    pressure_df = demand_tmp.merge(denom_tmp, on="_join_key", how="inner").drop(columns="_join_key")
    pressure_df["parking_pressure"] = np.where(
        pressure_df["potential_open_area_m2"] > 0,
        pressure_df["demand_area_m2"] / pressure_df["potential_open_area_m2"],
        np.nan,
    )
    pressure_df = pressure_df[np.isfinite(pressure_df["parking_pressure"])].copy()
    pressure_vals = pressure_df["parking_pressure"].to_numpy(dtype=float)

    pressure_fig, pressure_ax = plt.subplots(figsize=(7.5, 4.5))
    pressure_unique, pressure_counts = np.unique(np.round(pressure_vals, 4), return_counts=True)
    pressure_width = 0.7 * np.diff(pressure_unique).min() if len(pressure_unique) > 1 else 0.1
    pressure_ax.bar(pressure_unique, pressure_counts, width=pressure_width, alpha=0.85, edgecolor="black")
    pressure_mean = float(np.mean(pressure_vals))
    pressure_med = float(np.median(pressure_vals))
    pressure_ax.axvline(pressure_mean, linestyle="--", linewidth=2, label=f"Mean = {pressure_mean:.2f}")
    pressure_ax.axvline(pressure_med, linestyle=":", linewidth=2, label=f"Median = {pressure_med:.2f}")
    pressure_ax.set_title("Parking-pressure scenario distribution")
    pressure_ax.set_xlabel("Parking pressure (demand / potential area)")
    pressure_ax.set_ylabel("Number of scenarios")
    pressure_ax.grid(axis="y", alpha=0.3)
    pressure_ax.legend()
    plt.tight_layout()

    conflict_score = float(np.mean(pressure_vals > 1.0)) if len(pressure_vals) else float("nan")
    if conflict_score > 0.75:
        status = "High conflict / likely oversubscribed"
    elif pressure_med > 0.75:
        status = "High pressure"
    elif pressure_med > 0.4:
        status = "Moderate pressure"
    else:
        status = "Low pressure"

    pressure_summary_md = mo.md(
        rf"""
    ## Parking pressure

    \[
    R = \frac{{D}}{{A}}
    \]

    - Number of combined scenarios: **{len(pressure_df)}**
    - Mean pressure: **{np.mean(pressure_vals):.3f}**
    - Median pressure: **{np.median(pressure_vals):.3f}**
    - Min / Max: **{np.min(pressure_vals):.3f} / {np.max(pressure_vals):.3f}**
    - P10 / P90: **{np.percentile(pressure_vals, 10):.3f} / {np.percentile(pressure_vals, 90):.3f}**
    - Conflict score \(u = P(R > 1)\): **{conflict_score:.3f}**
    """
    )
    return (
        demand_fig,
        demand_summary_md,
        denom_fig,
        denom_summary_md,
        layer_fig,
        mask_fig,
        pressure_df,
        pressure_fig,
        pressure_summary_md,
    )


@app.cell(hide_code=True)
def _(demand_summary_md):
    demand_summary_md
    return


@app.cell(hide_code=True)
def _(demand_fig):
    demand_fig
    return


@app.cell(hide_code=True)
def _(denom_summary_md):
    denom_summary_md
    return


@app.cell(hide_code=True)
def _(denom_fig):
    denom_fig
    return


@app.cell(hide_code=True)
def _(pressure_summary_md):
    pressure_summary_md
    return


@app.cell(hide_code=True)
def _(mo, pressure_df):
    mo.ui.table(
        pressure_df[
            [
                "correction_factor",
                "effective_area_per_car_m2",
                "road_buffer_m",
                "road_keep_distance_m",
                "demand_area_m2",
                "potential_open_area_m2",
                "parking_pressure",
            ]
        ]
    )
    return


@app.cell(hide_code=True)
def _(pressure_fig):
    pressure_fig
    return


if __name__ == "__main__":
    app.run()
