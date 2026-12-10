# Korvo single-board clap test

[`Korvo_single_test.py`](Korvo_single_test.py) records one clap with two ESP32-S3-Korvo-1 microphones and prints the arrival-time difference, the hyperbola equation in metres, and the estimated far-field angle. The script includes the board firmware.

## Setup

Connect the board's **USB Power** port to a power supply and switch it on.
Connect **USB-to-UART** to the computer with a data-capable cable. From the
OwlMapper repository root, install the Python dependencies with `uv sync`.

### First run with factory firmware

Install ESP-IDF 5.4.2 with ESP32-S3 support once. See Espressif's
[macOS setup guide](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32s3/get-started/linux-macos-setup.html)
or [Windows setup guide](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32s3/get-started/windows-setup.html).
The script loads the installed toolchain automatically. For a custom
installation, set `IDF_PATH` to the SDK directory and `IDF_TOOLS_PATH` to the
tools directory if it also uses a custom location.

**This replaces the board's current firmware** and starts the first recording.
The first build needs internet access to fetch the codec driver.

```sh
uv run triangulation/Tests/Korvo_single_test.py --flash
```

### Later runs

Once the recorder is installed, run the test without `--flash`. These runs
only need uv and the Python dependencies.

```sh
uv run triangulation/Tests/Korvo_single_test.py
```

## Record and interpret a clap

Wait for **“Clap once now”**, then clap once at microphone height during the six-second recording. Leave the board connected while the samples transfer. The angle is measured from the left microphone toward the right. The two possible angles (`±`) correspond to mirror directions across that line.

The default microphone slots are `0` (left) and `2` (right), with a **0.030 m** baseline. Measure the centre-to-centre spacing of your pair. For example, if it measures 6.5 cm, use `--baseline 0.065`.

If the script cannot identify the board, run `uv run python -m serial.tools.list_ports -v` before and after reconnecting USB-to-UART. Add `--port PORT` to the flash or recording command and replace `PORT` with the new device, such as `COM5` on Windows.
