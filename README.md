# scape-post-processing
Helper code for the Leica SCAPE to post process resulting images.

## Fix OME-TIFF metadata

Leica SCAPE OME-TIFF exports store voxel sizes in metres and reuse the same IDs for every tile.
Imaris then fails to open the image directly as it needs the metadata to be in um. `fix_ome_metadata.py` fixes the
header only; the image data is never touched.

### Run without the repo

You only need one file and [pixi](https://pixi.sh) (installed on IMCF machines).

1. Download `fix_ome_metadata.py` from this repository and save it anywhere, for example in
   your Downloads folder. It does not have to be next to your data.
2. Open a terminal in the folder where you saved the file
   (Windows: right-click inside the folder in Explorer → "Open in Terminal").
3. Run it on your LAS X project folder (the folder with the `.xlef` and `.ome.tif` files):

```bash
pixi exec --spec tifffile python fix_ome_metadata.py "U:\path\to\Project001"
```

`pixi exec --spec tifffile` sets up a temporary Python with tifffile in it. The first run
downloads it and takes a minute; later runs start right away.

Without any option, the script only checks the files and changes nothing:

```text
Mosaic001.ome.tif
  - sizes/positions in m (Imaris reads 1 x 1 x 1 µm)
  - IDs used more than once: Pixels:0, Channel:0, Channel:1
  - all 24 tiles have the same stage position (fix with --positions)
  -> run again with --apply (fix in place) or --copy (fix a copy)
```

### Options

| Option | What it does |
| --- | --- |
| *(none)* | Check only, changes nothing. |
| `--apply` | Fix the file in place. The original header is first saved as `<file>.ome-backup.xml` next to it. |
| `--copy` | Write a fixed copy `<name>_fixed.ome.tif` next to the original and leave the original untouched. Needs as much free disk space as the file. |
| `--positions` | Also write the real tile positions from the LAS X `.xlif` files (for BigStitcher). Use together with `--apply` or `--copy`. |
| `--restore` | Undo `--apply`: puts the original header back from the backup. |

Examples, all run from the folder with `fix_ome_metadata.py`:

```bash
pixi exec --spec tifffile python fix_ome_metadata.py "U:\path\to\Project001" --apply
pixi exec --spec tifffile python fix_ome_metadata.py "U:\path\to\Project001" --copy --positions
pixi exec --spec tifffile python fix_ome_metadata.py "U:\path\to\Project001\Mosaic001.ome.tif" --restore
```

Good to know:
- The path can be a project folder (all `.ome.tif` files in it are handled) or a single `.ome.tif`.
- Put quotes around paths, especially if they contain spaces.
- Keep the `.ome-backup.xml` next to the file; without it `--restore` is not possible.
- Files that are already fixed are skipped, so running the script twice is safe.
- If you keep working on the data in LAS X, prefer `--copy`: LAS X reads its own project
  files and the original stays exactly as it was.

### Run with the repo

Clone the repository and run the tools through pixi tasks from the repo folder:

```bash
pixi run fix-metadata path/to/Project001
```

The options are the same as above, for example `pixi run fix-metadata path/to/Project001 --apply`.

---

## Crop large images in napari

Leica SCAPE datasets can easily be tens or hundreds of gigabytes, which makes them too large to open normally on most computers. `scape_crop.py` opens a [napari](https://napari.org) viewer built specifically to browse and crop these files safely without running out of memory:

- **Low memory usage:** Only the slice you are looking at is read from disk (or a network drive), instead of loading the entire file into RAM.
- **Fast preview:** If your LAS X project has a `Pyramid/` folder next to the `.ome.tif`, a lightweight downsampled preview loads automatically so scrolling is smooth.
- **Z and XY cropping:** Trim away empty slices in Z and empty background in X/Y, see the estimated output size in GB before saving, and export a smaller `.ome.tif` file.
- **Fix OME metadata without the terminal:** A second **Fix OME metadata** tab lets you pick a project folder and run the same Imaris/BigStitcher header fixes with a click.

### How to run it

From the cloned repository folder, run:

```bash
pixi run start
```

Or pass a specific file (opens in **SCAPE crop**) or project folder (opens in **Fix OME metadata**) right away:

```bash
pixi run start "U:\path\to\Project001\Mosaic001.ome.tif"
pixi run start "U:\path\to\Project001"
```

The first run downloads the Python and napari environment via [pixi](https://pixi.sh) and takes a few minutes, later runs are fast.

### How to use it

1. **Open a file:** In the **SCAPE crop** panel on the right, click **OME-TIFF** and choose your `.ome.tif` file (if you did not pass it on the command line).
2. **Choose a series:** If the file contains multiple series/tiles, pick the one you want from the **Series** dropdown.
3. **Wait for the preview (if available):** When a LAS X `Pyramid/` folder is present, a fast preview layer loads in the background while the `full res` layer stays hidden. You can turn the `full res` layer on to inspect in full detail.
4. **Pick the Z range:** Drag the two handles on the **Z range** slider to set the first and last slices to keep. The viewer jumps to whichever slice you drag it to for inspection.
5. **Crop in X and Y (optional):**
   - Click the **XY crop** layer in the layer list (bottom left).
   - Select the **Add rectangles** tool (top left) and draw a yellow rectangle around your sample.
6. **Check size and destination:** Look at the **Output** line to see the estimated file size (in GB), then choose where to save under **Save to**.
7. **Export:** Click **Crop and save**. A progress bar shows the export progress, and a new file named `<name>_s<series>_z..._y..._x....ome.tif` is written to your chosen folder.

### Fix OME metadata in napari

If you prefer not to use the terminal for `fix_ome_metadata.py`, switch to the **Fix OME metadata** tab on the right side of the napari window:

1. **Pick a folder:** Click **Project folder** and select your LAS X project folder. (If you already opened an image in **SCAPE crop**, its folder is filled in automatically and napari warns you if the header needs fixing.)
2. **Check the report:** The **Status** box immediately scans the headers and lists any issues found.
3. **Choose options:** Pick **Fix in place (saves backup)** or **Write fixed copy (`_fixed.ome.tif`)**, and optionally tick **Include tile positions from .xlif (BigStitcher)**.
4. **Apply or undo:** Click **Fix metadata** to run it in the background, or **Restore backup** to put the original headers back from `.ome-backup.xml`.

### Good to know

- **Your original file is never modified when cropping:** Cropping always writes a new `.ome.tif` file (with voxel sizes saved in `µm`).
- **Fixing a file that is currently open:** If an image is open in **SCAPE crop**, use **Write fixed copy** (or open a different file first) before fixing or restoring it in place.
- **3D view on large files:** Switching to 3D view is automatically blocked while a `full res` layer larger than 2 GB per channel is visible, so napari cannot accidentally fill your RAM. Hide `full res` if you want to inspect the downsampled preview in 3D.
