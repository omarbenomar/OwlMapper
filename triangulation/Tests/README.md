# Korvo single-board clap test

[`Korvo_single_test.py`](Korvo_single_test.py) records one clap with two ESP32-S3-Korvo-1 microphones and prints the arrival-time difference, the hyperbola equation in metres, and the estimated far-field angle. The script includes the board firmware.

## Set up on macOS

1. Connect the board's **USB Power** port to a power supply and switch it on. Connect its **USB-to-UART** port to your Mac with a data-capable cable.
2. From the OwlMapper repository root, run these commands once. Use this test directory for the remaining steps.

   ```sh
   cd triangulation/Tests
   python3 -m venv .venv
   .venv/bin/python -m pip install numpy pyserial
   ```

### First run with factory firmware on macOS

Install [ESP-IDF 5.4.2 for ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32s3/get-started/linux-macos-setup.html) if needed. Activate it in the same terminal. Adjust the path below if you installed it elsewhere.

```sh
source "$HOME/esp/esp-idf-v5.4.2/export.sh"
idf.py --version
```

Check that the version is `v5.4.2`, then run the command below. **This replaces the board's current firmware** and starts the first recording. The first build needs internet access to fetch the codec driver.

```sh
.venv/bin/python Korvo_single_test.py --flash
```

### Later runs on macOS

If the recorder firmware is already installed, run the following from `triangulation/Tests`. Later runs do not require ESP-IDF.

```sh
.venv/bin/python Korvo_single_test.py
```

## Set up on Windows

Power the board through **USB Power**, switch it on, and connect **USB-to-UART** to the PC with a data-capable cable. In PowerShell, start at the OwlMapper repository root. With Python 3.11 or newer installed, run this once:

```powershell
cd .\triangulation\Tests
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy pyserial
.\.venv\Scripts\python.exe -m serial.tools.list_ports -v
```

Find the board's COM port by comparing the list with USB-to-UART unplugged and plugged in. You can also check **Device Manager → Ports (COM & LPT)**. Replace `COM5` below with the port that appears. Close any serial monitor using that port.

### First run with factory firmware on Windows

Install **ESP-IDF v5.4.2** using [Espressif’s Windows setup guide](https://docs.espressif.com/projects/esp-idf/en/v5.4.2/esp32s3/get-started/windows-setup.html). Launch the **ESP-IDF PowerShell** environment supplied by the installer. In this new window, replace the example repository path below with your own.

**The flash command replaces the current firmware** and starts the first recording. It needs internet access for the first build.

```powershell
cd "C:\path\to\OwlMapper\triangulation\Tests"
python "$env:IDF_PATH\tools\idf.py" --version
.\.venv\Scripts\python.exe .\Korvo_single_test.py --port COM5 --flash
```

The version check should print `ESP-IDF v5.4.2`. If the board already has the recorder firmware, skip the flash step.

### Later runs on Windows

From the test directory in ordinary PowerShell, run:

```powershell
.\.venv\Scripts\python.exe .\Korvo_single_test.py --port COM5
```

## Record and interpret a clap

Wait for **“Clap once now”**, then clap once at microphone height during the six-second recording. Leave the board connected while the samples transfer. The angle is measured from the left microphone toward the right. The two possible angles (`±`) correspond to mirror directions across that line.

The default microphone slots are `0` (left) and `2` (right), with a **0.030 m** baseline. Measure the centre-to-centre spacing of your pair. For example, if it measures 6.5 cm, use `--baseline 0.065`.

On macOS, if the script cannot identify the board, list the serial ports with `.venv/bin/python -m serial.tools.list_ports -v`. Unplug and reconnect USB-to-UART to identify the port, then add `--port PORT` to the flash or recording command, replacing `PORT` with the device name shown.
