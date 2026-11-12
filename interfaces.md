# Interfaces

Each module runs and is tested on its own. General connects validated versions.

- **Edge AI outputs:** detected call, station/channel IDs, audio snippet, sample rate, recording time, and detection score.
- **General provides:** calls matched across stations, microphone positions, calibration, and clock alignment information.
- **Triangulation accepts:** matched audio snippets or supplied bearings/time differences. Standalone tests can use synthetic or manually selected events.
- **Triangulation outputs:** estimated position, uncertainty, and status: accepted, ambiguous, rejected, or failed.

Use seconds for time, metres for distance, and radians for angles. State the coordinate frame, timing reference, and measurement uncertainty. Use recorded audio timing, not network arrival time.

Agree on the exact data format before integration and record the module versions used.
