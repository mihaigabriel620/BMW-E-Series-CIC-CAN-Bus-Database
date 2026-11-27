# BMW-E-Series-CIC-CAN-Bus-Database
An extensive reverse-engineering project focused on the original BMW CIC iDrive system

# BMW E-Series CIC iDrive CAN Bus Database

An independent, in-depth reverse-engineering project documenting the BMW CIC (Car Information Computer) iDrive system, primarily focused on BMW E-Series vehicles, with potential applicability to early F-Series vehicles equipped with CIC.

## Features

- Firmware-derived CAN Bus database (DBC).
- CAN RX/TX identifiers, payloads and signal definitions.
- Transmission timing, triggers and coding dependencies.
- K-CAN network management and KWP2000 diagnostics.
- IHKA climate control, parking ventilation and auxiliary heating.
- PDC parking sensor and acoustic communication.
- Check Control warnings, gongs and acknowledgements.
- Car and Key Memory (CKM) personalization.
- KOMBI instrument cluster communication.
- Vehicle settings and comfort functions.
- ESP32, Arduino and MCP2515 integration.
- Virtual CIC emulation and aftermarket infotainment integration.

## Project Goal

Provide a comprehensive, accurate and publicly accessible technical reference for BMW enthusiasts, automotive developers, retrofit projects and reverse engineers.

The research combines original firmware analysis, decompilation, firmware execution and external technical references rather than relying solely on CAN captures.

## Compatibility

- **Primary focus:** BMW E-Series vehicles equipped with CIC iDrive.
- **Additional potential compatibility:** Early BMW F-Series vehicles equipped with CIC.
- **Primary research platform:** BMW E60/E61.
- **Network:** K-CAN.

CAN identifiers, payloads and functionality may vary depending on the vehicle platform, firmware version, equipment and coding.

## Accuracy and Verification

All findings distinguish between:

- Original firmware evidence.
- Executed firmware behaviour.
- Coding-dependent functionality.
- External technical references.
- Inferred meanings and hypotheses.

Unknown or partially decoded functionality is explicitly documented.

## Contributions

Contributions are welcome, including verified CAN captures, firmware-derived discoveries, corrections, additional vehicle compatibility findings and technical documentation.

## Disclaimer

This project is intended for research, education, interoperability and legitimate vehicle retrofits.

This is an independent project and is not affiliated with or endorsed by BMW AG.

No proprietary BMW firmware binaries are intended for distribution.

Always validate CAN commands in an isolated bench environment before transmitting them to a vehicle.

Use at your own risk.
