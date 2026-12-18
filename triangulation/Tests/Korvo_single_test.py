"""Locate one clap with a pair of ESP32-S3-Korvo-1 microphones.

Power the board, turn it on and connect its USB-to-UART port to the computer.
From the OwlMapper root, run:
    uv run triangulation/Tests/Korvo_single_test.py

Add --flash once to install the recorder firmware. The script automatically
uses a local ESP-IDF installation when flashing (5.5.6 or 5.4.2 by default).
"""
import argparse
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zlib

BASELINE_M = 0.065 # Set to the centre-to-centre spacing of your chosen pair (metres).
SOUND_SPEED = 343.0
RATE, SECONDS, SLOTS = 16000, 6, 4
MIC_PAIR = (0, 2)  # Left and right in our coordinates. Slot 1 was quiet on the test board.
UPSAMPLE = 32  # Correlation grid points per sample.


def usb_port():
    from serial.tools import list_ports
    ports = [p.device for p in list_ports.comports() if p.vid is not None]
    if len(ports) != 1:
        raise ValueError("Connect the powered board's USB-to-UART port, or specify "
                         f"--port PORT. USB serial ports found: {', '.join(ports) or 'none'}.")
    return ports[0]


def record(port_name):
    """Read one checksummed, interleaved recording from the ES7210 ADC."""
    import numpy as np
    import serial

    header = b"KORVO_MIC_TEST\n"
    nbytes = RATE * SECONDS * SLOTS * 2
    port = serial.Serial(baudrate=115200, timeout=3, write_timeout=3)
    port.dtr = port.rts = False
    port.port = port_name
    with port:
        port.rts = True  # Reset out of any unfinished transfer.
        time.sleep(0.12)
        port.rts = False
        # Read at the boot baud rate until the recorder switches UART speeds.
        time.sleep(2.8)
        port.reset_input_buffer()
        port.baudrate = 460800
        time.sleep(0.3)
        port.reset_input_buffer()
        port.write(b"r")
        # Some bytes from startup may still arrive through the USB-UART bridge.
        if not port.read_until(header, size=16384).endswith(header):
            raise ValueError("No recorder reply. Check board power and USB-to-UART. "
                             "If it runs other firmware, use --flash once.")
        print(f"Clap once now, at microphone height. Recording for {SECONDS} seconds.", flush=True)
        port.timeout = SECONDS + 25
        # The firmware sends the first audio byte only after capture finishes.
        raw = port.read(1)
        if raw:
            print("Recording finished. Transferring audio from the Korvo…", flush=True)
            raw += port.read(nbytes - 1)
        if len(raw) != nbytes or port.read(4) != zlib.crc32(raw).to_bytes(4, "little"):
            raise ValueError("Incomplete or corrupt recording. Check the cable and retry.")
    return np.frombuffer(raw, dtype="<i2").reshape(-1, SLOTS)


def clap_lag(pair):
    """Return right-minus-left delay in samples, using the start of the clap."""
    import numpy as np

    audio = pair.astype(float)
    audio -= np.median(audio, axis=0)
    # Find the first 1 ms block that is clearly louder than normal on both mics.
    peaks = np.abs(audio).reshape(-1, RATE // 1000, 2).max(axis=1)
    loud = np.flatnonzero(np.all(peaks > np.maximum(150, 6 * np.median(peaks, axis=0)), axis=1))
    if not loud.size:
        raise ValueError("No clear clap on both microphones. Clap closer and retry.")
    start = max(0, (int(loud[0]) - 2) * (RATE // 1000))
    left, right = audio[start:start + RATE // 125].T  # 8 ms to limit room echoes
    if len(left) < RATE // 125:
        raise ValueError("Clap was cut off. Retry earlier in the recording.")

    # Interpolate the cross-correlation peak. At 3 cm the full delay is only 1.4 samples.
    n, up = 2 * len(left), UPSAMPLE
    cross = np.fft.rfft(right, n) * np.fft.rfft(left, n).conj()
    cross[-1] *= 0.5  # The old Nyquist bin gains a conjugate when zero-padding.
    corr = np.fft.irfft(cross, n * up) * up
    peak = int(np.argmax(corr))
    if corr[peak] < 0.55 * np.linalg.norm(left) * np.linalg.norm(right):
        raise ValueError("The microphones did not hear a matching clap. Try a quieter spot.")
    return (peak if peak < len(corr) // 2 else peak - len(corr)) / up


def report(lag, baseline):
    delta = SOUND_SPEED * lag / RATE  # distance to right mic minus distance to left mic
    if abs(delta) > baseline + SOUND_SPEED / (2 * UPSAMPLE * RATE):
        raise ValueError("Delay exceeds the microphone spacing. Check --baseline, the slots, and echoes.")
    # At endfire rounding to the closest 1/32 sample can just exceed the limit.
    delta = min(baseline, max(-baseline, delta))
    f = baseline / 2
    angle = math.degrees(math.acos(-delta / baseline))
    print(f"Right minus left arrival time = {1e6 * lag / RATE:+.1f} us")
    print(f"Hyperbola (metres, origin midway between mics):\n"
          f"  sqrt((x - {f:g})^2 + y^2) - sqrt((x + {f:g})^2 + y^2) = {delta:+.6f}")
    if delta == 0:
        print("  Equal arrival times give the line x = 0.")
    elif abs(delta) == baseline:
        print(f"  Endfire gives the ray y = 0, x {'<=' if delta > 0 else '>='} {-f if delta > 0 else f:g}.")
    else:
        a2 = (delta / 2) ** 2
        print(f"  x^2 / {a2:.6g} - y^2 / {f*f - a2:.6g} = 1, "
              f"with x {'<' if delta > 0 else '>'} 0.")
    print(f"Far-field angle of arrival from +x (left mic toward right mic): ±{angle:.1f}°")
    print("Two microphones cannot distinguish mirror directions across their baseline.")


def esp_idf_command():
    """Find the installed SDK and prepare its environment for the flash child process."""
    env = os.environ.copy()
    home = Path.home()
    windows = sys.platform == "win32"
    tool_roots = [home / ".espressif"]
    if windows:
        tool_roots.append(Path(env.get("SystemDrive", "C:") + "/Espressif"))
    if "IDF_TOOLS_PATH" in env:
        tool_roots.insert(0, Path(env["IDF_TOOLS_PATH"]).expanduser())

    versions = ("5.5.6", "5.4.2") if windows else ("5.4.2", "5.5.6")
    roots = []
    for version in versions:
        roots.append(home / "esp" / f"esp-idf-v{version}")
        for tools in tool_roots:
            roots.extend([
                tools / "frameworks" / f"esp-idf-v{version}",
                tools / "frameworks" / f"v{version}" / "esp-idf",
            ])
    roots.append(home / "esp" / "esp-idf")
    if "IDF_PATH" in env:
        roots.insert(0, Path(env["IDF_PATH"]).expanduser())
    sdk = next((path for path in roots if (path / "tools" / "idf.py").is_file()), None)
    if sdk is None:
        raise ValueError("ESP-IDF was not found. Install ESP-IDF with ESP32-S3 support. "
                         "Set IDF_PATH to the SDK directory if it is in a custom location.")

    version_file = sdk / "tools" / "cmake" / "version.cmake"
    try:
        version_parts = dict(re.findall(r"set\(\s*IDF_VERSION_(MAJOR|MINOR)\s+(\d+)\s*\)",
                                        version_file.read_text(encoding="utf-8")))
        sdk_series = f"{version_parts['MAJOR']}.{version_parts['MINOR']}"
    except (OSError, KeyError) as error:
        raise ValueError(f"Could not read the ESP-IDF version from {version_file}.") from error

    if "IDF_TOOLS_PATH" not in env:
        frameworks = next((parent for parent in sdk.parents[:2] if parent.name == "frameworks"), None)
        if frameworks is not None:
            tool_roots.insert(0, frameworks.parent)
    env_pattern = f"idf{sdk_series}_py*_env"
    envs = [
        (tools, path) for tools in dict.fromkeys(tool_roots)
        for path in sorted((tools / "python_env").glob(env_pattern), reverse=True)
    ]
    if "IDF_PYTHON_ENV_PATH" in env:
        configured_env = Path(env["IDF_PYTHON_ENV_PATH"]).expanduser()
        marker = configured_env / "idf_version.txt"
        if ((marker.is_file() and marker.read_text(encoding="utf-8").strip() == sdk_series)
                or (not marker.is_file() and configured_env.match(env_pattern))):
            envs.insert(0, (tool_roots[0], configured_env))
    python_bin = Path("Scripts/python.exe" if windows else "bin/python")
    for tools, python_env in envs:
        python = python_env / python_bin
        if python.is_file():
            break
    else:
        raise ValueError(f"The ESP-IDF {sdk_series} Python environment was not found. Install the ESP32-S3 tools "
                         "with Espressif's installer or set IDF_TOOLS_PATH to their directory.")

    env.update(IDF_PATH=str(sdk), IDF_TOOLS_PATH=str(tools), IDF_PYTHON_ENV_PATH=str(python_env))
    env.pop("VIRTUAL_ENV", None)
    print(f"Using ESP-IDF from {sdk}", flush=True)
    exports = subprocess.run(
        [str(python), str(sdk / "tools" / "idf_tools.py"), "export", "--format=key-value"],
        env=env, check=True, stdout=subprocess.PIPE, text=True,
    ).stdout
    for line in exports.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.isidentifier():
            if key == "PATH":
                value = value.replace("%PATH%" if windows else "$PATH", env.get("PATH", ""))
            env[key] = value
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    return [str(python), str(sdk / "tools" / "idf.py")], env


def flash(port):
    """Build the included recorder in a temporary ESP-IDF project and install it."""
    command, env = esp_idf_command()
    with tempfile.TemporaryDirectory(prefix="korvo_clap_") as folder:
        project = Path(folder)
        main = project / "main"
        main.mkdir()
        (project / "CMakeLists.txt").write_text(
            'cmake_minimum_required(VERSION 3.16)\n'
            'include($ENV{IDF_PATH}/tools/cmake/project.cmake)\nproject(korvo_clap)\n')
        (main / "CMakeLists.txt").write_text(
            'idf_component_register(SRCS "recorder.c" INCLUDE_DIRS "." '
            'REQUIRES esp_driver_i2s esp_driver_i2c esp_driver_uart esp_codec_dev)\n')
        (main / "idf_component.yml").write_text('dependencies:\n  espressif/esp_codec_dev: "1.5.4"\n')
        (project / "sdkconfig.defaults").write_text(
            'CONFIG_SPIRAM=y\nCONFIG_SPIRAM_MODE_OCT=y\nCONFIG_CODEC_ES7210_SUPPORT=y\n')
        (main / "recorder.c").write_text(RECORDER_C)
        subprocess.run([*command, "-D", "IDF_TARGET=esp32s3", "-p", port, "flash"],
                       cwd=folder, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="USB-to-UART serial port (auto-detected by default)")
    parser.add_argument("--baseline", type=float, default=BASELINE_M, help="mic spacing in metres (default %(default)g)")
    parser.add_argument("--slots", nargs=2, type=int, default=MIC_PAIR, choices=range(SLOTS),
                        metavar=("LEFT", "RIGHT"), help="ADC slot numbers (default 0 2)")
    parser.add_argument("--flash", action="store_true", help="replace board firmware with the included recorder first")
    args = parser.parse_args()
    if not math.isfinite(args.baseline) or args.baseline <= 0:
        parser.error("--baseline must be a finite positive distance in metres")
    if args.slots[0] == args.slots[1]:
        parser.error("choose two different microphone slots")
    try:
        import numpy
        import serial
    except ImportError:
        parser.exit(1, "Run uv sync from the OwlMapper root to install numpy and pyserial.\n")
    try:
        port = args.port or usb_port()
        print(f"Using {port}, slots {args.slots[0]} and {args.slots[1]}, spacing {args.baseline:g} m.", flush=True)
        if args.flash:
            flash(port)
        audio = record(port)
        report(clap_lag(audio[:, args.slots]), args.baseline)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


# Board-side setup. Kept here so --flash also works from a copy of this file alone.
RECORDER_C = r"""
#define SAMPLE_RATE 16000
#define SLOTS 4  // ES7210 sends four ADC slots.

#include "driver/i2c_master.h"
#include "driver/i2s_tdm.h"
#include "esp_codec_dev.h"
#include "esp_codec_dev_defaults.h"
#include "esp_err.h"

static inline esp_codec_dev_handle_t microphone_init(void)
{
    // ESP32-S3-KORVO-1: I2C SDA=1/SCL=2, ADC MCLK=20/BCLK=10/WS=9/DIN=11.
    i2c_master_bus_handle_t bus;
    i2c_master_bus_config_t i2c = {
        .i2c_port = I2C_NUM_0, .sda_io_num = 1, .scl_io_num = 2,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    ESP_ERROR_CHECK(i2c_new_master_bus(&i2c, &bus));
    i2s_chan_handle_t rx;
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    ESP_ERROR_CHECK(i2s_new_channel(&chan, NULL, &rx));
    i2s_tdm_config_t tdm = {
        .clk_cfg = I2S_TDM_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
        .slot_cfg = I2S_TDM_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO,
            I2S_TDM_SLOT0 | I2S_TDM_SLOT1 | I2S_TDM_SLOT2 | I2S_TDM_SLOT3),
        .gpio_cfg = {.mclk = 20, .bclk = 10, .ws = 9, .dout = -1, .din = 11},
    };
    ESP_ERROR_CHECK(i2s_channel_init_tdm_mode(rx, &tdm));
    ESP_ERROR_CHECK(i2s_channel_enable(rx));
    audio_codec_i2s_cfg_t data_cfg = {.port = I2S_NUM_1, .rx_handle = rx};
    const audio_codec_data_if_t *data = audio_codec_new_i2s_data(&data_cfg);
    audio_codec_i2c_cfg_t ctrl_cfg = {
        .port = I2C_NUM_0, .addr = ES7210_CODEC_DEFAULT_ADDR, .bus_handle = bus,
    };
    const audio_codec_ctrl_if_t *ctrl = audio_codec_new_i2c_ctrl(&ctrl_cfg);
    ESP_ERROR_CHECK(data && ctrl ? ESP_OK : ESP_ERR_NO_MEM);
    es7210_codec_cfg_t adc_cfg = {
        .ctrl_if = ctrl,
        .mic_selected = ES7210_SEL_MIC1 | ES7210_SEL_MIC2 |
                        ES7210_SEL_MIC3 | ES7210_SEL_MIC4,
    };
    const audio_codec_if_t *adc = es7210_codec_new(&adc_cfg);
    ESP_ERROR_CHECK(adc ? ESP_OK : ESP_ERR_NO_MEM);
    esp_codec_dev_cfg_t dev_cfg = {
        .dev_type = ESP_CODEC_DEV_TYPE_IN, .codec_if = adc, .data_if = data,
    };
    esp_codec_dev_handle_t dev = esp_codec_dev_new(&dev_cfg);
    ESP_ERROR_CHECK(dev ? ESP_OK : ESP_ERR_NO_MEM);
    esp_codec_dev_sample_info_t format = {
        .sample_rate = SAMPLE_RATE, .channel = SLOTS, .bits_per_sample = 16,
    };
    ESP_ERROR_CHECK(esp_codec_dev_open(dev, &format));
    ESP_ERROR_CHECK(esp_codec_dev_set_in_gain(dev, 24.0f));
    return dev;
}

/* ESP32-S3-Korvo-1. Send 'r' over USB-to-UART to record six seconds. */
#include <stdint.h>
#include "driver/uart.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_rom_crc.h"

#define FRAMES 256
#define SECONDS 6
#define PORT UART_NUM_0

void app_main(void)
{
    const size_t block_size = FRAMES * SLOTS * sizeof(int16_t);
    const size_t capture_size = SAMPLE_RATE * SECONDS * SLOTS * sizeof(int16_t);
    uint8_t *samples = heap_caps_malloc(capture_size, MALLOC_CAP_SPIRAM);
    ESP_ERROR_CHECK(samples ? ESP_OK : ESP_ERR_NO_MEM);
    static const char header[] = "KORVO_MIC_TEST\n";
    esp_codec_dev_handle_t mic = microphone_init();
    ESP_ERROR_CHECK(uart_driver_install(PORT, 256, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_wait_tx_done(PORT, pdMS_TO_TICKS(100)));
    esp_log_level_set("*", ESP_LOG_NONE);
    ESP_ERROR_CHECK(uart_set_baudrate(PORT, 460800));

    for (;;) {
        // Keep draining the microphone so each recording starts with fresh audio.
        ESP_ERROR_CHECK(esp_codec_dev_read(mic, samples, block_size));
        uint8_t command;
        if (uart_read_bytes(PORT, &command, 1, 0) != 1 || command != 'r')
            continue;

        uart_write_bytes(PORT, header, sizeof(header) - 1);
        for (size_t offset = 0; offset < capture_size; offset += block_size)
            ESP_ERROR_CHECK(esp_codec_dev_read(mic, samples + offset, block_size));

        uint32_t crc = esp_rom_crc32_le(0, samples, capture_size);
        uart_write_bytes(PORT, samples, capture_size);
        uart_write_bytes(PORT, &crc, sizeof(crc));
        // Discard the audio queued by I2S while the WAV data was transferred.
        for (int i = 0; i < 32; ++i)
            ESP_ERROR_CHECK(esp_codec_dev_read(mic, samples, block_size));
    }
}
"""


if __name__ == "__main__":
    main()
