# CartSense

CartSense is a local Python prototype for processing product images and video. Its pipeline is:

`image/video → YOLOX ONNX detection → ByteTrack → barcode association → identification → cart events`

The included detector recognizes generic COCO objects, not grocery SKUs. A catalogue barcode can identify a SKU; other evidence may need operator review. Catalogue prices are sample data, and the app does not process payments.

## Requirements

- macOS 12+ (Apple Silicon or Intel) or Windows 10/11, 64-bit
- Python 3.10–3.12
- Internet access for the first dependency installation
- About 2 GB of free disk space recommended for Python packages and generated videos

The ONNX model, sample image, and sample catalogue are included. Model weights are not downloaded at runtime. Detection runs on CPU by default when an accelerator provider is unavailable; macOS CoreML is used when ONNX Runtime offers it.

## Quick start

### macOS

From Terminal, enter the project folder and run:

```bash
chmod +x setup-macos.sh
./setup-macos.sh
source .venv/bin/activate
python cli.py image data/samples/bus.jpg
```

The setup script creates `.venv`, upgrades pip, and installs dependencies. If macOS does not have Python 3.10–3.12, install Python 3.12 from [python.org](https://www.python.org/downloads/) or with Homebrew (`brew install python@3.12`), then rerun the script.

### Windows

Open PowerShell in the project folder and run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\setup-windows.ps1
.\.venv\Scripts\Activate.ps1
python cli.py image data/samples/bus.jpg
```

If Python is not installed, install Python 3.12 from [python.org](https://www.python.org/downloads/windows/) and enable **Add python.exe to PATH**. The setup script also accepts the Python launcher (`py -3.12`) when available.

## Run CartSense

Activate the virtual environment first (see above), then run any of these from the project folder:

```bash
python cli.py image data/samples/bus.jpg                 # save outputs/annotated.jpg
python cli.py demo                                        # synthetic end-to-end walkthrough
python cli.py video path/to/clip.mp4 --out outputs/out.mp4
python cli.py live 0                                      # default camera; Q/Esc closes the video window
python -m streamlit run app.py                            # browser dashboard
```

On Windows, use `py` instead of `python` if that is the command registered by your installation. Camera access may need to be enabled for Terminal/PowerShell in the operating system privacy settings. To use a different camera, pass its index, such as `python cli.py live 1`.

For Streamlit, open the local URL printed in the terminal (usually `http://localhost:8501`). Stop a running command with `Ctrl+C`.

## Live cart behaviour

Run `python cli.py live 0` to open the live inspection window. The window displays:

- Live annotated detections and ByteTrack track IDs
- Per-object detector scores and lifecycle state
- Barcode identity evidence and latency/diagnostics
- The current cart items and running total
- Final cart and event summary when the camera is stopped

When a tracked object moves into the configured cart zone and is identified, it is added automatically. When the same object leaves the zone, it is removed and the subtotal is recalculated.

The demo catalogue currently maps these detected COCO classes to sample SKUs priced at **$10.00 USD each**:

| Detected class | SKU         |
| -------------- | ----------- |
| `cell phone`   | `SKU-PHONE` |
| `mouse`        | `SKU-MOUSE` |
| `cup`          | `SKU-CUP`   |
| `pen`          | `SKU-PEN`   |

The included YOLOX Tiny model supports `cell phone`, `mouse`, and `cup`. It does not include a COCO `pen` class, so `pen` requires a compatible detector model or OCR/class adapter before it can be detected. The live class mappings are automatic because a class has exactly one catalogue SKU; barcodes remain a separate verification source.

Use **Reset camera, tracker, and cart** in the live window if tracking or cart state becomes stuck. It clears the active session, tracking IDs, inventory lifecycle, event engine, and selected UI state. The Streamlit dashboard has a matching **Reset demo session** action for its session and camera snapshot.

## Project map

- `app.py`: Streamlit dashboard for uploaded images/videos, cart review, and manual events.
- `cli.py`: image, video, camera, and synthetic demo commands.
- `src/`: detection, tracking, barcode decoding, identification, event processing, cart, and billing modules.
- `config/config.yaml`: model, event zone, tracker, and catalogue settings.
- `models/`: included YOLOX Tiny ONNX model.
- `data/catalog.json`: editable sample catalogue. `data/local_learned_rules.json` stores local operator rules when created.
- `outputs/`: generated annotations and demo videos.

Resource paths in the config are resolved from the project/config location, so the app can also be launched while another directory is the current working directory. Input and output paths you provide on the command line are interpreted relative to the current directory.

## Development checks

Install the development tools in the active virtual environment:

```bash
python -m pip install -r requirements-dev.txt
python -m black --check .
python -m pyflakes app.py cli.py src tests
python -m pytest -q
```

Black formatting is configured in `pyproject.toml`. The test suite covers the local event, inventory, billing, barcode, and pipeline logic; it does not measure real-world grocery recognition accuracy.

## Internet deployment (Render)

The root `render.yaml` and `Dockerfile` define a Render web service for the Streamlit dashboard. The demo is public by default; to enable the optional shared-password gate, set both `CARTSENSE_ENABLE_AUTH=true` and `CARTSENSE_ACCESS_PASSWORD` in Render. Do not upload sensitive images or video to the public demo. The Blueprint requests a paid 1 CPU / 2 GB plan; review Render's current price before deploying. Existing services keep their current compute plan, so upgrade the service in Render if it still shows a wake-up screen after inactivity. Paid plans do not spin down. The app uses CPU inference on Linux and keeps the model loaded in the running process. The detector is shared to avoid duplicate model loads, while each browser session has its own cart.

After deployment, Render will show the DNS record needed for `cartsense.haraziz.in`. Add that record with your domain's DNS provider, then verify the domain in Render; Render provisions HTTPS automatically. The hosted dashboard supports image/video uploads up to 50 MB and webcam snapshots over HTTPS. Annotated video results can be previewed and downloaded. `python cli.py live 0` is for a camera attached to the machine running the command, not the hosted server.

## Notes

- The configured camera zone is in `config/config.yaml`. Items already inside the zone when first seen do not produce an ADD event; the pipeline needs evidence of movement into it.
- Unknown or conflicting barcode evidence is sent for review. The in-memory tracking IDs are not durable product identities.
- Barcode decoding uses zxing-cpp with OpenCV fallback. OCR is optional, disabled by default, and not called from the frame pipeline.
- `index.html` is a separate legacy browser demo and does not share the Python cart/event ledger.
- Detector and event thresholds are engineering defaults, not calibrated performance claims. The sample data is not a real grocery evaluation set.

## Troubleshooting

- **`python` not found on Windows:** try `py -3.12`, or reinstall Python with PATH enabled.
- **Package install fails:** confirm Python is 64-bit and between 3.10 and 3.12, activate `.venv`, then rerun the platform setup script.
- **Camera cannot open:** close other camera apps, check OS camera privacy permissions, and try another camera index.
- **Dashboard command not found:** activate `.venv` and run `python -m streamlit run app.py`.
- **Video output is missing:** check the terminal error and confirm the output folder is writable; outputs are written under `outputs/` by default.
