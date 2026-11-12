# Triangulation

Estimate the position of an owl call using bearing triangulation, time differences of arrival (TDoA), or a combination of both.

This module runs independently of Edge AI and General. Inputs can be synthetic measurements, controlled recordings, or manually selected calls. See [interfaces](../interfaces.md).

## Pipeline

1. Load audio snippets or bearing/time-difference measurements.
2. Check microphone positions, calibration, and clock alignment required by the method.
3. Estimate bearings or time differences from audio when needed.
4. Solve for the source position.
5. Return the position, uncertainty, and any ambiguity or failure reason.

## Validation before integration

- Define accuracy and success-rate targets before evaluation.
- Test synthetic cases with known source positions.
- Evaluate independent recordings from surveyed source positions; keep these separate from calibration data.
- Test noise, echoes, clock errors, missing stations, and poor geometry.
- Report position errors, success and rejection rates, and uncertainty coverage, including failures.

Only integrate into General after meeting the agreed targets. Record the solver version, validation results, and limitations. Do not count a bearing and the delay used to derive it as independent measurements.

## Status

Planning stage. No solver or field performance has been validated yet.
