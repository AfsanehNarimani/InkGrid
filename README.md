# InkGrid

Persian handwriting dataset generator for OCR experiments, built with Python and PyQt6.
Create nine separate PNGs and a seamless 3×3 grid, with expected labels and per-image metadata.

![InkGrid desktop preview using synthetic input](preview.png)

## Run

Use Python 3.11 in the extracted project directory.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m inkgrid
```

On Windows use `py -3.11 -m venv .venv` and activate with `.venv\Scripts\Activate.ps1` in PowerShell.

## Using the desktop app

The interface is in Persian. Start with the local preview to see a temporary grid with synthetic numbers. Preview cells are limited to 512 pixels per side. Previewing is free and does not send any requests to OpenRouter.

1. Choose synthetic data, a local CSV file, or OpenRouter.
2. Select the sample type. Mixed mode creates three card-only images, three IBAN-only images, and three images with both numbers per grid.
3. Set the grid count, cell size in pixels, maximum camera angle in degrees, and random seed.
4. Choose a private output directory and start generation. To resume an interrupted run, use the same input, settings, and directory. Choose a new directory when changing settings.

### Local CSV input

Use a UTF-8 CSV with columns named `pan` and `iban`. Each row must contain both a 16-digit card number and a 24-digit Iranian IBAN with an optional `IR` prefix. Store both fields as text to preserve leading zeros. The generator skips incomplete pairs and cycles through the available pairs when it runs out.

**Privacy:** Generated images, labels, and metadata contain the supplied numbers. Keep input and output files outside the repository. CSV data stays on your device.

## Generation modes

Local rendering uses procedural pen strokes, simulated surfaces and perspective. It does not reproduce real photographs. The optional paid OpenRouter mode uses only synthetic inputs. Set the OPENROUTER_API_KEY environment variable before launching and enter a compatible image model ID. Each new grid requests nine images. Cancellation waits for the current request. The client expects a square inline base64 image.

Each grid directory contains 1.png through 9.png, matching JSON files, grid.png and expected.csv. All expected labels are unverified. Check visible digits against labels before training, especially for AI images. Split related numbers across datasets carefully to avoid leakage.

## CLI and tests

```bash
python -m inkgrid.generate --grids 2 --kind mixed --size 768 --out results/demo
python -m pip install pytest
python -m pytest -q
```
