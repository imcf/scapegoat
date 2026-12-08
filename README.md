<p align="left">
  <img src="images/logo.png" alt="scapegoat logo" width="100" />
</p>

# scapegoat

**scapegoat** is a post-processing tool for Leica Viventis SCAPE `.ome.tif` datasets: **fixing OME-TIFF metadata** and **browsing/cropping large images lazily** in *napari*.

- **Fix OME-TIFF metadata:** Repairs voxel units (metres → `µm`), duplicate tile IDs, and optional stage positions without touching image data. Can be run standalone from the terminal ([see Fix OME-TIFF metadata](#fix-ome-tiff-metadata)) or with a click inside the napari app ([see Fix OME metadata tab](#fix-ome-metadata-tab)).
- **Browse & crop in napari:** Lazily view multi-GB SCAPE images, crop them in Z and X/Y, and save smaller `.ome.tif` files — with the metadata fixer built in as a second tab ([see Crop large images in napari](#crop-large-images-in-napari)).

---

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

Leica SCAPE datasets can easily be tens or hundreds of gigabytes, which makes them too large to open normally on most computers. `scape_crop.py` opens a [napari](https://napari.org) viewer built to browse, crop, and fix metadata on these files without running out of memory:

- **Low memory usage:** Only the slice you are looking at is read from disk (or a network drive).
- **Fast preview:** If a LAS X `Pyramid/` folder sits next to the `.ome.tif`, a lightweight downsampled preview loads automatically while `full res` stays hidden (toggle it on anytime for full detail).
- **Z and XY cropping:** Trim empty space and export a smaller `.ome.tif`.
- **Fix OME metadata without the terminal:** Run the Imaris/BigStitcher header fixes directly from a second tab.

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

Once open, switch between **SCAPE crop** and **Fix OME metadata** using the tabs at the bottom right (highlighted in red):

![napari window showing the SCAPE crop and Fix OME metadata tabs](images/tabs_scr.png)

### SCAPE crop tab

![SCAPE crop tab](images/crop-tab.png)

Using the controls shown above:

1. **Open an image:** Pick your `.ome.tif` under **OME-TIFF** and, if it has multiple tiles/series, choose one under **Series**.
2. **Pick the Z range:** Drag the **Z range** handles to set the first and last slices to keep — the viewer jumps to whichever slice you drag to.
3. **Crop in X and Y (optional):** Select the **XY crop** layer (bottom left), pick the **Add rectangles** tool (top left), and draw a yellow rectangle around your sample.
4. **Export:** Check the estimated file size under **Output**, pick a folder under **Save to**, and click **Crop and save**. A new `<name>_s<series>_z..._y..._x....ome.tif` file is written without modifying the original.

### Fix OME metadata tab

![Fix OME metadata tab](images/ome-metadata-tab.png)

Using the controls shown above:

1. **Pick a folder:** Choose your LAS X project folder under **Project folder** — **Status** automatically scans the headers and lists any issues. *(If you already opened a file in **SCAPE crop**, its folder is filled in for you and napari warns you if the header needs fixing.)*
2. **Choose options & run:** Pick the **Mode** (in-place with backup, or fixed copy), optionally tick **Include tile positions from .xlif (BigStitcher)**, and click **Fix metadata** (or **Restore backup** to undo an in-place fix).

### Good to know

- **Your original file is never modified when cropping:** Cropping always writes a new `.ome.tif` file (with voxel sizes saved in `µm`).
- **Fixing a file that is currently open:** If an image is open in **SCAPE crop**, use **Write fixed copy** (or open a different file first) before fixing or restoring it in place.
- **3D view on large files:** Switching to 3D view is automatically blocked while a `full res` layer larger than 2 GB per channel is visible, so napari cannot accidentally fill your RAM. Hide `full res` if you want to inspect the downsampled preview in 3D.
