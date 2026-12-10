import os
import sys  # type: ignore
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("NAPARI_ASYNC", "1")


def _format_meta_line(line):
    if "-> run again with --apply" in line:
        return '  -> Click "Fix metadata" to apply'
    return line


def main():
    # Windowless Windows GUI launchers (pythonw.exe) leave stdout/stderr as None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    import fix_ome_metadata
    import napari
    import numpy as np
    import ometiff
    from magicgui.widgets import (
        CheckBox,
        ComboBox,
        Container,
        FileEdit,
        Label,
        ProgressBar,
        PushButton,
        RangeSlider,
        TextEdit,
    )
    from napari.qt.threading import thread_worker
    from napari.utils.notifications import show_info, show_warning

    viewer = napari.Viewer(title="SCAPEgoat")
    logo = Path(__file__).resolve().parent / "images" / "logo.png"
    if logo.exists():
        from qtpy.QtGui import QIcon

        viewer.window._qt_window.setWindowIcon(QIcon(str(logo)))

    state = {}  # current file: path, series, info, dims (axes without C), scale

    src = FileEdit(label="OME-TIFF", filter="*.ome.tif*")
    # callable choices: napari re-evaluates dock combo boxes whenever layers change
    series = ComboBox(
        label="Series",
        choices=lambda _: [
            (f"{i}: {s['axes']} {s['shape']}", i)
            for i, s in enumerate(state.get("all", []))
        ],
    )
    zrange = RangeSlider(label="Z range")
    out_dir = FileEdit(label="Save to", mode="d", value=Path.home())
    size_lbl = Label(label="Output")
    crop_btn = PushButton(text="Crop and save")
    progress = ProgressBar(label="Progress", max=100)
    crop_dock = viewer.window.add_dock_widget(
        Container(widgets=[src, series, zrange, out_dir, size_lbl, crop_btn, progress]),
        name="SCAPE crop",
        area="right",
    )

    # --- Fix OME metadata tab ---
    meta_state = {"busy": False, "scan_id": 0}
    meta_dir = FileEdit(label="Project folder", mode="d")
    meta_mode = ComboBox(
        label="Mode",
        choices=[
            ("Fix in place (saves backup)", "apply"),
            ("Write fixed copy (_fixed.ome.tif)", "copy"),
        ],
    )
    meta_positions = CheckBox(
        text="Include tile positions from .xlif (BigStitcher)", value=False
    )
    meta_fix_btn = PushButton(text="Fix metadata", enabled=False)
    meta_restore_btn = PushButton(text="Restore backup", enabled=False)
    meta_progress = ProgressBar(label="Progress", max=100)
    meta_log = TextEdit(label="Status")
    meta_log.native.setReadOnly(True)
    fix_dock = viewer.window.add_dock_widget(
        Container(
            widgets=[
                meta_dir,
                meta_mode,
                meta_positions,
                meta_fix_btn,
                meta_restore_btn,
                meta_progress,
                meta_log,
            ]
        ),
        name="Fix OME metadata",
        area="right",
        tabify=True,
    )
    crop_dock.raise_()

    def _is_open_in_crop(files):
        open_path = state.get("path")
        if open_path is None:
            return False
        resolved = open_path.resolve()
        return any(f.resolve() == resolved for f in files)

    def _set_meta_busy(busy):
        meta_state["busy"] = busy
        meta_dir.enabled = not busy
        meta_mode.enabled = not busy
        meta_positions.enabled = not busy
        if busy:
            meta_fix_btn.enabled = False
            meta_restore_btn.enabled = False

    def scan_metadata(*_):
        """Dry-run check on the selected project folder."""
        if meta_state["busy"]:
            return
        path = Path(meta_dir.value) if meta_dir.value else None
        if not path or not path.exists():
            meta_log.value = ""
            meta_fix_btn.enabled = False
            meta_restore_btn.enabled = False
            return

        meta_state["scan_id"] += 1
        scan_id = meta_state["scan_id"]
        positions = meta_positions.value
        meta_log.value = "Scanning OME-TIFF headers ..."
        meta_fix_btn.enabled = False
        meta_restore_btn.enabled = False

        def _scan():
            files = fix_ome_metadata.find_files(path)
            if not files:
                return [f"No .ome.tif files found in {path}"], False, False
            lines = []
            for f in files:
                fix_ome_metadata.process(
                    f, mode=None, positions=positions, log=lines.append
                )
            has_backups = any(fix_ome_metadata.backup_path(f).exists() for f in files)
            return [_format_meta_line(line) for line in lines], True, has_backups

        def _on_done(result):
            if scan_id != meta_state["scan_id"] or meta_state["busy"]:
                return
            lines, has_files, has_backups = result
            meta_log.value = "\n".join(lines).lstrip("\n")
            meta_fix_btn.enabled = has_files
            meta_restore_btn.enabled = has_backups

        worker = thread_worker(_scan)()
        worker.returned.connect(_on_done)
        worker.errored.connect(
            lambda err: (
                setattr(meta_log, "value", f"Error scanning folder: {err}")
                if scan_id == meta_state["scan_id"]
                else None
            )
        )
        worker.start()

    def _run_meta_action(action):
        """Run fix (apply/copy) or restore across all .ome.tif files in meta_dir."""
        path = Path(meta_dir.value) if meta_dir.value else None
        if not path or not path.exists():
            return show_warning("Select a project folder first.")
        files = fix_ome_metadata.find_files(path)
        if not files:
            return show_warning(f"No .ome.tif files in {path}")
        if action in ("apply", "restore") and _is_open_in_crop(files):
            return show_warning(
                "A file in this folder is currently open in SCAPE crop. "
                "Use 'Write fixed copy' or open a different file before modifying it in place."
            )

        positions = meta_positions.value
        _set_meta_busy(True)
        meta_progress.value = 0
        meta_log.value = ""
        accumulated = []

        def _work():
            for i, f in enumerate(files):
                if action == "copy":
                    yield round(100 * i / len(files)), f"\nWorking on {f.name} ..."
                lines = []
                if action == "restore":
                    fix_ome_metadata.restore(f, log=lines.append)
                else:
                    fix_ome_metadata.process(
                        f, mode=action, positions=positions, log=lines.append
                    )
                yield round(100 * (i + 1) / len(files)), "\n".join(lines)

        def _on_yield(update):
            pct, text = update
            meta_progress.value = pct
            if text:
                accumulated.append(text)
                meta_log.value = "\n".join(accumulated).lstrip("\n")

        def _on_done():
            _set_meta_busy(False)
            has_backups = any(fix_ome_metadata.backup_path(f).exists() for f in files)
            meta_fix_btn.enabled = True
            meta_restore_btn.enabled = has_backups

        worker = thread_worker(_work)()
        worker.yielded.connect(_on_yield)
        worker.returned.connect(
            lambda _: show_info(
                "Original OME headers restored"
                if action == "restore"
                else "OME metadata fix finished"
            )
        )
        worker.errored.connect(
            lambda err: show_warning(f"Metadata action failed: {err}")
        )
        worker.finished.connect(_on_done)
        worker.start()

    def open_file(path):
        state["all"] = ometiff.describe(path)
        with series.changed.blocked():
            series.reset_choices()
        load_series(series.value)

        # Pre-fill the Fix OME metadata tab with this file's folder and warn if Imaris issues exist
        if not meta_state["busy"]:
            meta_dir.value = Path(path).parent
        xml = fix_ome_metadata.read_header(path)
        if xml:
            clean, trailing = fix_ome_metadata.clean_xml(xml)
            found = fix_ome_metadata.problems(ET.fromstring(clean))
            if trailing or any("stage position" not in p for p in found):
                show_warning(
                    "OME metadata needs fixing for Imaris — see the 'Fix OME metadata' tab"
                )

    def load_series(i):
        info = state["all"][i]
        axes, dims = info["axes"], info["axes"].replace("C", "")
        scale = [info["scale"].get(a, 1) for a in dims]
        size = dict(zip(axes, info["shape"]))
        state.update(
            path=Path(src.value), series=i, info=info, dims=dims, scale=scale, z=None
        )

        data = ometiff.open_lazy(state["path"], i)
        level = ometiff.pyramid_level(state["path"])
        # contrast: LAS X histogram if present (no reads), else the middle plane of each channel
        clims = ometiff.histo_contrast(state["path"], info["bits"])
        if clims is None:
            mid = data[
                tuple(
                    size["Z"] // 2 if a == "Z" else 0 if a == "T" else slice(None)
                    for a in axes[:-2]
                )
            ]
            clims = ometiff.percentiles(
                np.asarray(mid), axes.replace("Z", "").replace("T", "")
            )

        viewer.layers.clear()
        viewer.add_image(
            data,
            name="full res",
            visible=level is None,  # hidden layers are not read; switch on for detail
            scale=scale,
            blending="additive",
            channel_axis=axes.index("C") if "C" in axes else None,
            contrast_limits=clims if "C" in axes else clims[0],
        )
        viewer.add_shapes(
            ndim=len(dims),
            scale=scale,
            name="XY crop",
            edge_color="yellow",
            face_color="transparent",
        ).events.data.connect(update_size)
        viewer.dims.axis_labels = list(dims)
        zrange.max, zrange.value = size["Z"] - 1, (0, size["Z"] - 1)
        update_size()

        if level is not None:
            key = (state["path"], i)
            worker = thread_worker(ometiff.load_level)(level, i, axes)
            # ignore the result if the user switched file/series meanwhile
            worker.returned.connect(
                lambda prev: (
                    add_preview(prev, level.name)
                    if key == (state["path"], state["series"])
                    else None
                )
            )
            worker.start()
            show_info(f"Loading preview {level.name} ...")

    def add_preview(prev, name):
        """In-RAM pyramid level, scaled onto full-res coordinates."""
        axes = state["info"]["axes"]
        bins = [
            round(n / m)
            for a, n, m in zip(axes, state["info"]["shape"], prev.shape)
            if a != "C"
        ]
        clims = ometiff.percentiles(prev, axes, step=8)
        viewer.add_image(
            prev,
            name=name,
            scale=[s * b for s, b in zip(state["scale"], bins)],
            translate=[
                s * (b - 1) / 2 for s, b in zip(state["scale"], bins)
            ],  # bin centres
            blending="additive",
            channel_axis=axes.index("C") if "C" in axes else None,
            contrast_limits=clims if "C" in axes else clims[0],
        )
        viewer.layers.move(
            viewer.layers.index("XY crop"), len(viewer.layers)
        )  # keep crop box on top

    def crop_ranges():
        """{axis: (start, stop)} from the z slider and the last drawn rectangle."""
        lo, hi = zrange.value
        ranges = {"Z": (lo, hi + 1)}
        rects = viewer.layers["XY crop"].data
        if rects:
            size = dict(zip(state["info"]["axes"], state["info"]["shape"]))
            (y0, x0), (y1, x1) = rects[-1][:, -2:].min(0), rects[-1][:, -2:].max(
                0
            )  # pixel coords
            ranges["Y"] = int(np.clip(y0, 0, size["Y"])), int(
                np.clip(np.ceil(y1), 0, size["Y"])
            )
            ranges["X"] = int(np.clip(x0, 0, size["X"])), int(
                np.clip(np.ceil(x1), 0, size["X"])
            )
        return ranges

    def update_size(*_):
        """Update the size label based on the current crop ranges."""
        info, ranges = state["info"], crop_ranges()
        n = np.prod(
            [
                ranges[a][1] - ranges[a][0] if a in ranges else s
                for a, s in zip(info["axes"], info["shape"])
            ]
        )
        size_lbl.value = f"{n * info['dtype'].itemsize / 1e9:.1f} GB   {ranges}"

    def on_z(value):
        # jump the viewer to whichever end of the range moved
        prev = state["z"] or value
        viewer.dims.set_current_step(
            state["dims"].index("Z"), value[1] if value[1] != prev[1] else value[0]
        )
        state["z"] = value
        update_size()

    def run_crop():
        """Crop the current series to the rectangle and Z range, stream to disk."""
        ranges = crop_ranges()
        if any(hi <= lo for lo, hi in ranges.values()):
            return show_warning(f"Empty crop {ranges}: rectangle outside the image?")
        tag = "_".join(f"{a.lower()}{lo}-{hi - 1}" for a, (lo, hi) in ranges.items())
        dst = (
            Path(out_dir.value)
            / f"{state['path'].name.removesuffix('.ome.tif')}_s{state['series']}_{tag}.ome.tif"
        )
        worker = thread_worker(ometiff.crop)(
            state["path"], dst, state["series"], ranges
        )
        worker.yielded.connect(lambda p: setattr(progress, "value", round(100 * p)))
        worker.returned.connect(lambda _: show_info(f"Saved {dst}"))
        worker.finished.connect(lambda: setattr(crop_btn, "enabled", True))
        crop_btn.enabled = False
        worker.start()

    def stay_2d(event):
        """3D needs whole channels in RAM; PlaneGuard refused the read, so switch back."""
        big = any(
            l.visible and isinstance(l.data, ometiff.PlaneGuard) and l.data.too_big
            for l in viewer.layers
        )
        if event.value == 3 and big:
            viewer.dims.ndisplay = 2
            show_warning(
                f"3D disabled: each channel is over {ometiff.PlaneGuard.max_bytes / 1e9:.0f} GB"
            )

    viewer.dims.events.ndisplay.connect(stay_2d)
    src.changed.connect(open_file)
    series.changed.connect(load_series)
    zrange.changed.connect(on_z)
    crop_btn.clicked.connect(run_crop)
    meta_dir.changed.connect(scan_metadata)
    meta_positions.changed.connect(scan_metadata)
    meta_fix_btn.clicked.connect(lambda: _run_meta_action(meta_mode.value))
    meta_restore_btn.clicked.connect(lambda: _run_meta_action("restore"))

    if len(sys.argv) > 1:
        arg = Path(sys.argv[1])
        if arg.is_dir():
            meta_dir.value = arg
            fix_dock.raise_()
        else:
            src.value = arg
    napari.run()


if __name__ == "__main__":
    main()
