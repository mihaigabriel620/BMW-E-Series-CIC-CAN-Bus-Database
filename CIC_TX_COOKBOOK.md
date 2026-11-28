# CIC TX cookbook: acting as the E60/E61 CIC on K-CAN

Goal: send every frame the real CIC would send (ESP32 + MCP2515 + `esp32_sim`), with exact bytes, the receiver, the conditions and an honest label.
Offline research only: nothing here was sent to a car. Labels: original_firmware | configured_capability | inferred_meaning | external_reference | hypothesis. Final-audit chapters use VERIFIED-EXECUTED / VERIFIED-STATIC / INFERRED / EXTERNAL / HYPOTHESIS / UNRESOLVED (mapping: README.md, "Confirmed vs hypothesis").

> **Counts (read this first).** About **94 real RX** messages (the CIC listens to 94 gateway-mapped IDs) and **54 real TX** messages (the CIC sends these IDs). The other rows of `docs/ALL_CAN_IDS.csv` are **mechanisms or ranges, not separate messages**: **227** diagnostic entries (ISO-TP ID range the IOC accepts and answers: 0x600+address), **127** network-management listen IDs (0x4xx NM range) and **29** diagnostic RX entries. 534 rows = 94 RX + 54 TX + 383 range entries (227 + 127 + 29) + 3 rows for the two boot IDs and the CIC's own NM slot.

## How to send a frame
1. Find the function in a chapter below, or run `python tools/make_payload.py --list <name or ID>`.
2. `python tools/make_payload.py <MessageName|0xID> Signal=value ... [--zero] [--period SLOT:MS]` prints the CAN ID, DLC, hex bytes and the ESP32 serial line. It refuses values the receiver is known to reject (1D8 bytes 0-3 > 100, program not in 1,2,3,5,8,16,32; 1E0 program not 16/32; 3E2 height > 100; 2A2 heat and ventilation both On).
3. Type the printed line on the ESP32 serial console (115200): `tx <id hex> <bytes>` sends one frame; `txp <slot 0..3> <id hex> <period_ms> <bytes>` repeats it; `txp <slot> off` stops. These work for every ID, independent of the n62/n63/n67/n73 switches. While the simulator sleeps after a car sleep acknowledge the `txp` slots pause (SIMULATOR_SPEC.md 2.1); `tx` is always sent. On a bench without a car the sketch sends nothing until a real NM frame arrives, and stops again after 60 s without one (SIMULATOR_SPEC.md 3); use `nm 0` there to keep `txp` running.
4. Untouched fields: by default the ROM default (usually FF = "no change"); `--zero` writes 0 into every untouched signal instead (the HMI's "no request" style, needed to reproduce the recipes).

## Conventions
- All frames are standard 11-bit IDs, DLC as listed, Intel bit numbering (LSB0 start bit), unused bytes FF. K-CAN is 100 kbit/s.
- Almost every CIC TX frame is **event-driven** (sent when the HMI changes the value, with an inhibit time of 50-200 ms); only 0x2AE/0x356/0x357/0x358 are cyclic (10001.2 ms, inferred from tick counts) and 0x2CE has a power-state one-shot. Real repeat periods for climate are not established.
- CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2).
- The gateway only sends a frame in gateway mode 1 and when the E60 coding predicate for that route is true (`docs/ALL_CAN_IDS.csv` column condition). A real receiver may ignore frames it is not coded for.
- Receiving-module names are inferred from FBlock/class names unless marked original_firmware. Body-domain programs (CAS3, LM60/LM260/LM460, DWA360, ALC60, HKL61, SM6065, KBM60, RLS260) were read or executed later (chapters 17d and 18, park-ckm and sender-modules); no FRM program was available.

## 1. Climate (IHKA)

The basic IHKA is driven with 0x1D8/0x1E0 (distribution, stratification, program). No CIC frame switches the A/C. The A/C button can be pressed over diagnostics: 6F1 78 05 30 55 07 00 07 FF (toggle, needs 0x130 with KL15 on; executed on the interpreter, not tried on a car; CLIMATE.md, ihka-ac-hunt/RECIPES.md). Read 0x242 byte0 bits 0-1 first, send it once (serial `ac`), never in a `txp` slot, and not while ISTA is talking to the IHKA (INFERRED); never use 0x23A for the A/C (corrections to RECIPES.md: ihka-ac-hunt/VERIFY.md).

### 0x1D8 CIC_ClimateDriverControl_1D8

| item | value |
|---|---|
| controls | Driver climate control: air distribution values 0..2, stratification (vent warmer/colder), program. |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` (gateway ROM default; the IHKA rejects it). The DBC start value is the accepted baseline `0A 50 0A 32 80 FF FF FF`; make_payload.py starts from it and keeps the two unmapped bits 0-1 of byte 4 set: `0A 50 0A 32 83 FF FF FF`, the byte4 form of the executed example |
| MOST source | `71.00.220.0` (Climate::CAirConditionDRControl) |
| external name | Operation of Air Conditioning Distribution FA [13] <M_ASK/CCC_GW> (external_reference) |
| preconditions | IHKA coding 0x206C.0=0 only accepts 0/50/100 on the slider. Frame rejected as a whole if any of bytes 0-3 > 100 or program not in {1,2,3,5,8,16,32}. Direction of stratification is a hypothesis. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | AirDistribution_Value0_Driver | 0..255 |  |
| 8 | 8 | AirDistribution_Value1_Driver | 0..255 |  |
| 16 | 8 | AirDistribution_Value2_Driver | 0..255 |  |
| 24 | 8 | Stratification_Driver | 0..255 |  |
| 34 | 6 | Program_Driver | 0..63 | Climate program 0..63 (builder rejects >63) -> CAN bits 34..39 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- distribution 10/20/30, stratification 50, program 32 (CLIMATE.md executed example): `0A 14 1E 32 83 FF FF FF` -> serial `tx 1D8 0A 14 1E 32 83 FF FF FF`  (`python tools/make_payload.py 0x1D8 AirDistribution_Value0_Driver=10 AirDistribution_Value1_Driver=20 AirDistribution_Value2_Driver=30 Stratification_Driver=50 Program_Driver=32`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x1D8` shows them with value tables).
3. `python tools/make_payload.py 0x1D8 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 1D8 <bytes>`; use `txp <slot> 1D8 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Sent on every change (inhibit 50 ms); the real repeat period is unknown, so repeat it yourself (txp) if the IHKA falls back. No CIC frame switches the A/C; for the diagnostic A/C key press see CLIMATE.md.

### 0x1E0 CIC_ClimatePassengerControl_1E0

| item | value |
|---|---|
| controls | Passenger climate control: distribution values 1 and 2, program. |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` (gateway ROM default; the IHKA rejects it). The DBC start value and make_payload.py use the accepted baseline `FF 50 0A FF 80 FF FF FF` instead |
| MOST source | `71.00.221.0` (Climate::CAirConditionPSControl) |
| external name | Operation of air-conditioning distribution BF [7] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Program must be 16 or 32; values 0..100. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 8 | 8 | AirDistribution_Value1_Passenger | 0..255 |  |
| 16 | 8 | AirDistribution_Value2_Passenger | 0..255 |  |
| 34 | 6 | Program_Passenger | 0..63 | Passenger program 0..63 -> CAN bits 34..39 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- passenger distribution 10/20, program 32: `FF 0A 14 FF 80 FF FF FF` -> serial `tx 1E0 FF 0A 14 FF 80 FF FF FF`  (`python tools/make_payload.py 0x1E0 AirDistribution_Value1_Passenger=10 AirDistribution_Value2_Passenger=20 Program_Passenger=32`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x1E0` shows them with value tables).
3. `python tools/make_payload.py 0x1E0 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 1E0 <bytes>`; use `txp <slot> 1E0 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x1E2 CIC_ClimateSyncRequest_1E2

| item | value |
|---|---|
| controls | Climate sync flag (driver -> passenger), bits 10-11. |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `71.00.200.0` (Climate::CACFront) |
| external name | Operation of front air-conditioning [11] <M_ASK/CCC_GW> (external_reference) |
| preconditions | It is NOT the A/C button. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv); meaning from release CLIMATE.md (IHKA executed) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 10 | 2 | SyncFlag_Request | 0=SyncFlag_Clear, 1=SyncFlag_Set, 2=NoChange, 3=NoChange_ROMdefault | ACFront byte3 bits0..1 -> CAN bits 10..11 (= IHKA sync flag $39.0, not A/C; see CLIMATE.md). HmiMain builds only a GET (OP=1) for ACFront, no Set |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- set sync flag: `FF F7` -> serial `tx 1E2 FF F7`  (`python tools/make_payload.py 0x1E2 SyncFlag_Request=SyncFlag_Set`)
- clear sync flag: `FF F3` -> serial `tx 1E2 FF F3`  (`python tools/make_payload.py 0x1E2 SyncFlag_Request=SyncFlag_Clear`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x1E2` shows them with value tables).
3. `python tools/make_payload.py 0x1E2 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 1E2 <bytes>`; use `txp <slot> 1E2 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x228 CIC_ClimateRecircStep_228

| item | value |
|---|---|
| controls | Special function button: step recirculation / AUC. |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `10.01.253.C` (ManMachineInterface::CActionSpecialFunctionButtonMFL) |
| external name | Operation Special Function [8] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Only the exact payload 01 00 acts (512 payloads tested). |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)+original_firmware(IHKB60 executed) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | RecircStep_Byte0 | 1=Step | ActionSpecialFunctionButtonMFL u16 (MOST bytes0..1 BE -> CAN LE). 0x0001 steps recirculation/AUC on the IHKA (ihka/README.md, executed) |
| 8 | 8 | RecircStep_Byte1 | 0=Required_0 | high byte of the u16 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- step recirculation: `01 00` -> serial `tx 228 01 00`  (`python tools/make_payload.py 0x228 RecircStep_Byte0=Step RecircStep_Byte1=0`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x228` shows them with value tables).
3. `python tools/make_payload.py 0x228 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 228 <bytes>`; use `txp <slot> 228 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x25C CIC_ClimateCabrioProgram_25C

| item | value |
|---|---|
| controls | Cabrio add-on program (open-top climate program). |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `71.00.300.0` (Climate::CAirConditionAddOnProgramCabrio) |
| external name | Operation Climate Additional Programmes [2] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Cabrio coding on the IHKA (not verified for the owner car). |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CabrioProgram | 1=Clear_0758_1(static), 2=Set_0758_1(executed) | Cabrio climate add-on program 0..3 (builder rejects >3); HMI sends 2 when terminal or folding-top status changes (cabrio; that an E61 never needs it is INFERRED, the IHKA coding source of $206E.5 is UNRESOLVED) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- set program flag: `FE FF` -> serial `tx 25C FE FF`  (`python tools/make_payload.py 0x25C CabrioProgram=2`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x25C` shows them with value tables).
3. `python tools/make_payload.py 0x25C Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 25C <bytes>`; use `txp <slot> 25C <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3DE CIC_ClimateConfig_3DE

| item | value |
|---|---|
| controls | Climate configuration CKM (IHKA personal settings). |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 3 (unused bytes FF) |
| ROM default payload | `FF FF FF` |
| MOST source | `71.00.400.0` (Climate::CConfigIHKA) |
| external name | Climate Configuration CKM [5] <M_ASK/CCC_GW> (external_reference) |
| preconditions | IHKA (IHKB60 = IHKH60 code). Only byte0 bits 4-7 are read: bits 4-5 = climate style "soft", bits 6-7 = climate style "intensive"; 1 = off, 2 = on, 3 = no change; both on → neither. The IHKA echoes on 0x3DF (3 sends, about 200 ms apart, with KL_R on). With basis coding (0x206C.0 = 0) the IHKA ignores 0x3DE and sends no 0x3DF. Bits 0-3, byte1 and byte2 are ignored.  Names: INFERRED from the KLIMASTIL coding; routing VERIFIED-EXECUTED. A "2" for one style is ignored while the other style is on and its field is 3 (no change). To switch style, send the other field as 1 in the same frame (byte0 `6F` = soft, `9F` = intensive; executed). No CAN setter for the blower and temperature offsets shown in 0x3DF was found (the diagnostic setter was only partially executed). |
| label | VERIFIED-EXECUTED (IHKB60/IHKH60, final-audit/park-ckm); names INFERRED |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_IHKA_F2 | 0..3 | ConfigIHKA field (RX twin 0x3DF range). No HmiMain request builder for ConfigIHKA |
| 2 | 2 | CKM_IHKA_F3 | 0..3 | ConfigIHKA field (RX twin 0x3DF range). No HmiMain request builder for ConfigIHKA |
| 4 | 2 | CKM_IHKA_ClimateStyle_Soft | 1=Off, 2=On, 3=NoChange | climate style "soft" (byte0 bits 4-5; IHKA echoes it as $0615.1 + 1 in 0x3DF). Name INFERRED from the KLIMASTIL coding |
| 6 | 2 | CKM_IHKA_ClimateStyle_Intensive | 1=Off, 2=On, 3=NoChange | climate style "intensive" (byte0 bits 6-7; echoed as $0615.0 + 1). Name INFERRED |
| 8 | 3 | CKM_IHKA_F6 | 0..7 | ConfigIHKA field (RX twin 0x3DF range). No HmiMain request builder for ConfigIHKA |
| 11 | 4 | CKM_IHKA_F7 | 0..15 | ConfigIHKA field (RX twin 0x3DF range). No HmiMain request builder for ConfigIHKA |
| 16 | 2 | CKM_IHKA_F8 | 0..3 | ConfigIHKA field (RX twin 0x3DF range). No HmiMain request builder for ConfigIHKA |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3DE` shows them with value tables).
3. `python tools/make_payload.py 0x3DE Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3DE <bytes>`; use `txp <slot> 3DE <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Names are INFERRED from the KLIMASTIL coding; routing VERIFIED-EXECUTED (final-audit park-ckm). Both styles on = neither takes effect.

### 0x339 CIC_ClimateConfig_339

| item | value |
|---|---|
| controls | Status "display external functions" (MOST status from another unit, forwarded to the IHKA). |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `CF.01.310.C` (no HmiMain class) |
| external name | Status Display External Functions [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Produced by a MOST status server, not by an HMI request. |
| label | original_firmware(gateway table+IHKA RX table); name external_reference (gist: Status Display External Functions) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | Cfg339_Field_b0_2 | 0..3 | 2-bit field of CF.01.310 status (FktID name not bound); consumed by the IHKA (IHKA RX table) |
| 2 | 2 | Cfg339_Field_b2_2 | 0..3 | 2-bit field of CF.01.310 status (FktID name not bound); consumed by the IHKA (IHKA RX table) |
| 4 | 2 | Cfg339_Field_b4_2 | 0..3 | 2-bit field of CF.01.310 status (FktID name not bound); consumed by the IHKA (IHKA RX table) |
| 6 | 2 | Cfg339_Field_b6_2 | 0..3 | 2-bit field of CF.01.310 status (FktID name not bound); consumed by the IHKA (IHKA RX table) |
| 8 | 8 | Cfg339_Byte1_to_0184 | 0..255 | byte field of CF.01.310 status |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x339` shows them with value tables).
3. `python tools/make_payload.py 0x339 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 339 <bytes>`; use `txp <slot> 339 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x1DC GW_TX_SeatHeatingLamination_1DC

| item | value |
|---|---|
| controls | Seat-heating layering (two signed nibbles). |
| receiving module | Seat-heating / climate side (module not in the evidence; inferred_meaning) |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `88 88` |
| MOST source | `71.00.244.0` (Climate::CSeatHeatingLamination) |
| external name | Operation of seat heating layering [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | -8 (nibble 8) = no change; the default 88 means no change on both. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); seat (driver/passenger) order hypothesis |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | SeatHeatLayering_1 | 8=NoChange | Seat-heating layering (cushion/backrest distribution) field 1: signed -8..7 (builder rejects >7 and <-8), CAN nibble two's complement; -8 (0x8) = no change. Def |
| 4 | 4 | SeatHeatLayering_2 | 8=NoChange | Seat-heating layering field 2, same coding |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- layering 1 = +2, 2 = no change: `82 88` -> serial `tx 1DC 82 88`  (`python tools/make_payload.py 0x1DC SeatHeatLayering_1=2 SeatHeatLayering_2=8`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x1DC` shows them with value tables).
3. `python tools/make_payload.py 0x1DC Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 1DC <bytes>`; use `txp <slot> 1DC <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 2. Parked ventilation / parked heating and timers

Standlueftung and Standheizung. IHKB60 (basic) and IHKH60 (high) run byte-identical code. Only coding 0x206C.0 KLIMA_SG_ART and the hardware differ. Ventilation needs the high coding bit; heating needs 0x206D.0 STANDHEIZUNG (VERIFIED-STATIC / VERIFIED-EXECUTED, final-audit/park-ckm). Remote start of the engine does not exist.

### 0x2A2 CIC_ClimateParkFunctions_2A2

| item | value |
|---|---|
| controls | Parked ventilation (Standlueftung) and parked heating (Standheizung) on/off. |
| receiving module | IHKA (climate controller; original_firmware: IHKB60 receive table); heating is then forwarded by the IHKA to the fuel heater on 0x2F4 |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `71.00.230.0` (Climate::CParkFunctions) |
| external name | Operation of Climate Stand Functions [5] <M_ASK/CCC_GW> (external_reference) |
| preconditions | KL15 off (0x130 bits 2-3 not 1). With KL_R on and KL15 off the request is accepted, but the IHKA then uses its normal-mode blower path instead of the park blower target (static); in the harness that gave no blower demand and the run ended about 200 ms later (executed without the blower mock; behaviour with a running normal-mode blower is unresolved). Ventilation: 0x206C.0 = 1; heating: 0x206D.0 = 1; the two exclude each other. 0x3B3 byte5 bits2-3 must not be 2: power management "switch off parked consumers" refuses the start and stops a running function within 100 ms. Run time = EEPROM $11C4 minutes for values 0..50 (ventilation) or $11C3 × 10 min for values 0..5 (heating); out-of-range values fall back to 28 min / 30 min, so 28 and 30 min are fallbacks, not maxima. Real values are not in SP-Daten. Minutes assume K-CAN 100 kbit/s (EXTERNAL). |
| label | covered by features/FEATURES.json |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | ParkHeating_Request | 0=Off_HMI_never_sends, 1=Off, 2=On, 3=NoRequest | see features/FEATURES.json (IHKA executed) |
| 2 | 2 | ParkVentilation_Request | 0=Off_HMI_never_sends, 1=Off, 2=On, 3=NoRequest | see features/FEATURES.json (IHKA executed) |
| 4 | 2 | ParkFunction_MOSTbyte4 | 0..3 | see features/FEATURES.json (IHKA executed) |
| 8 | 2 | ParkFunction_Preconditioning_MOSTbyte6 | 0..3 | see features/FEATURES.json (IHKA executed) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- ventilation ON: `C9 FC` -> serial `tx 2A2 C9 FC`  (`python tools/make_payload.py 0x2A2 ParkVentilation_Request=On ParkHeating_Request=Off ParkFunction_MOSTbyte4=0 ParkFunction_Preconditioning_MOSTbyte6=0`)
- heating ON: `C6 FC` -> serial `tx 2A2 C6 FC`  (`python tools/make_payload.py 0x2A2 ParkVentilation_Request=Off ParkHeating_Request=On ParkFunction_MOSTbyte4=0 ParkFunction_Preconditioning_MOSTbyte6=0`)
- both OFF: `C5 FC` -> serial `tx 2A2 C5 FC`  (`python tools/make_payload.py 0x2A2 ParkVentilation_Request=Off ParkHeating_Request=Off ParkFunction_MOSTbyte4=0 ParkFunction_Preconditioning_MOSTbyte6=0`)

**How to build it**
1. Check 0x130 shows KL15 off (byte0 00 or 01).
2. python tools/make_payload.py 0x2A2 ParkVentilation_Request=On ParkHeating_Request=Off ParkFunction_MOSTbyte4=0 ParkFunction_Preconditioning_MOSTbyte6=0
3. Serial: tx 2A2 C9 FC
4. Expect 0x2F0 = 48 35 (ventilation active + blower). 00 35 means the IHKA is coded "basis" and offers no park ventilation.

*Note:* Send once per press (event, 200 ms inhibit). Rule: byte0 = C0 | vent<<2 | heat, byte1 = FC. Status: IHKA 0x2F0, 3 sends 160 ms apart, the first one 10..260 ms after the request (harness); a refused request is answered the same way with the unchanged state (bits 2-3 ventilation, 8-9 heating: 0 not available, 1 off, 2 active; bits 6-7 = 1 park blower running). Stops: 2A2 field = 1, KL15 on, 0x3B3 byte5 bits2-3 = 2, 0x1DA = 01, run time over. Key fob: 0x1DA byte0 = 02 starts ventilation after a delay (EEPROM parameter), 01 stops it.

**Power management (0x3B3, received, not sent by the CIC; final-audit park-ckm).** 0x3B3 byte5 bits2-3 = `PM_ControlParkConsumer`: values 0/1 = allowed, 2 = switch off parked consumers, 3 = no change. Byte5 bits0-1 = `PM_RequestParkConsumer`: value 1 = parked consumers must register.
- With the request field at 1 (KL15 and KL_R off), the IHKA announces each park run on 0x5F8 (DLC 8): `08 05 00 FD` (heating) or `08 06 00 FD` (ventilation) at the start and `08 05 00 FE` / `08 06 00 FE` at the end, each sent 3 times.
- After a switch-off, the IHKA sends 0x5F8 `40 DE 00 29` once KL_R is on **with KL15 off**. With KL15 on the same four bytes go to a different buffer whose frame is not identified (static). Reading this as a check-control request is INFERRED.
- 0x3B4 bytes0-1: the IHKA scales the 12-bit raw value by 0.15, so 0x42B = 16.0. Above 16.0 for 50 evaluations (about 5 s) the blower demand is forced to 0 (VERIFIED-EXECUTED). A zero demand normally clears the blower flag $0772.1, and a clear flag ends the run at 3A:A3BE (INFERRED from the static chain; two untraced flags can keep the blower flag). The earlier "the run continues" result came from a harness mock that forced that flag and is not a result.

Labels: VERIFIED-EXECUTED for the 0x3B3 fields and the 0x5F8 bytes; volt unit INFERRED.

### 0x5E2 GW_TX_ServiceInquiry_5E2

| item | value |
|---|---|
| controls | Services frame, multiplexed by byte0: 0x11 = park-heating/ventilation timer to the Kombi (E0.00.506); 0x40/0x41 check-control messages; 0x01 service inquiry; 0x08 power management; 0x0C subnetwork request. |
| receiving module | Instrument cluster (Kombi, MOST FBlock E0; module identity inferred_meaning); the Kombi answers on 0x5E0 |
| Kombi reaction | VERIFIED-EXECUTED (final-audit/f2mc): ServiceInquiry `01 <ID hi> <ID lo>` makes the Kombi re-send that frame once in its next 20 ms task call (executed delays 1 and 14 ms; executed for 1B4 205 2BA 2C0 2CA 2F8 311 312 328 330 336 338 35C 35E 360 362 364 366 367 394 5E0). Timer set `11 03 00 01 06 1E FD FF` is answered with `5E0 10 03 00 01 01 FF FF FF` three times 150 ms apart, then `5E0 11 03 00 01 06 1E FD FF` four times 150 ms apart. |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `01 FF FF FF FF FF FF FF` |
| MOST source | `C9.00.201.0` (Services::CServiceInquiry) |
| external name | Services <CCC_GW/M_ASK> (external_reference) |
| preconditions | Timer: Kombi must support the timer FBlock (not verified on the owner car). |
| label | original_firmware(gateway table) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | MUX_B0 [selector] | 0..255 |  |
| 8 | 8 | Timer_M4 [mux 0x11] | 0..255 | KombiInterface Timer Set: builder b2 u8, b3..4 u16, b5..7 u8, b8 0..3. Callers: preconditioning direct activation (features round) |
| 16 | 8 | Timer_M3 [mux 0x11] | 0..255 | Services mux field (see release DBC MUX_B0 and features round for E0.00.506 timer) |
| 24 | 8 | ParkTimer_Number [mux 0x11] | 1=Timer1, 2=Timer2 | Services mux field (see release DBC MUX_B0 and features round for E0.00.506 timer) |
| 32 | 8 | ParkTimer_Hour [mux 0x11] | 0..255 |  |
| 40 | 8 | ParkTimer_Minute [mux 0x11] | 0..255 | Services mux field (see release DBC MUX_B0 and features round for E0.00.506 timer) |
| 48 | 2 | ParkTimer_Active [mux 0x11] | 0=Off, 1=On | Services mux field (see release DBC MUX_B0 and features round for E0.00.506 timer) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- timer 1 06:30 on: `11 03 00 01 06 1E FD FF` -> serial `tx 5E2 11 03 00 01 06 1E FD FF`  (`python tools/make_payload.py 0x5E2 MUX_B0=0x11 Timer_M4=3 Timer_M3=0 ParkTimer_Number=Timer1 ParkTimer_Hour=6 ParkTimer_Minute=30 ParkTimer_Active=On`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x5E2` shows them with value tables).
3. `python tools/make_payload.py 0x5E2 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 5E2 <bytes>`; use `txp <slot> 5E2 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Timer example from FEATURES.json: 11 03 00 01 06 1E FD FF (timer 1 06:30 on); timer 2 uses byte3 = 02; "off" ends in FC FF. Only mux 0x11 is detailed here; the other mux groups are in the DBC.

## 3. Comfort settings (CKM) and personalisation

CKM = Comfort/Personal-Settings frames to the body domain. CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2).

### 0x3D4 GW_TX_ConfigZV_3D4

| item | value |
|---|---|
| controls | Central locking CKM: unlock mode, relock after 2 min, lock after drive-off, unlock trigger. |
| receiving module | CAS3 (member of its raw-ID table; RX role inferred from the table structure) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C10.0` (Vehicle::CConfigZV) |
| external name | Configuration Central Locking CKM [3] <M_ASK/CCC_GW> (external_reference) |
| preconditions | CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2). |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_ZV_UnlockMode | 0=NoRequest, 1=AllDoors, 2=DriversDoor, 3=NoChange_Invalid | Central locking: doors unlocked on first press |
| 2 | 2 | CKM_ZV_RelockAfter2Min | 0=NoRequest, 1=Off, 2=On, 3=NoChange_Invalid | Central locking: lock doors after two minutes (auto relock) |
| 4 | 2 | CKM_ZV_LockAfterDriveOff | 0=NoRequest, 1=Off, 2=On, 3=NoChange_Invalid | Central locking: lock after start of driving |
| 6 | 2 | CKM_ZV_UnlockTrigger | 0=NoRequest, 1=Key_buttons, 2=ComfortEntry | Which unlock path the UnlockMode applies to: driver-door/all-doors buttons send 1, comfort-entry button sends 2 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- unlock driver door only: `42 FF` -> serial `tx 3D4 42 FF`  (`python tools/make_payload.py 0x3D4 CKM_ZV_UnlockMode=DriversDoor CKM_ZV_UnlockTrigger=Key_buttons --zero`)
- unlock all doors: `41 FF` -> serial `tx 3D4 41 FF`  (`python tools/make_payload.py 0x3D4 CKM_ZV_UnlockMode=AllDoors CKM_ZV_UnlockTrigger=Key_buttons --zero`)
- relock after 2 min ON: `08 FF` -> serial `tx 3D4 08 FF`  (`python tools/make_payload.py 0x3D4 CKM_ZV_RelockAfter2Min=On --zero`)
- relock after 2 min OFF: `04 FF` -> serial `tx 3D4 04 FF`  (`python tools/make_payload.py 0x3D4 CKM_ZV_RelockAfter2Min=Off --zero`)
- lock after drive-off ON: `20 FF` -> serial `tx 3D4 20 FF`  (`python tools/make_payload.py 0x3D4 CKM_ZV_LockAfterDriveOff=On --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3D4` shows them with value tables).
3. `python tools/make_payload.py 0x3D4 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3D4 <bytes>`; use `txp <slot> 3D4 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Use --zero so untouched fields send 0 (no request) like the HMI; the ROM default FF would send 3 (no change), which is also valid but writes nothing.

### 0x3D6 GW_TX_ConfigDWA_3D6

| item | value |
|---|---|
| controls | DWA (alarm) CKM: optical and acoustic confirmation of lock/unlock (each written in two fields together). |
| receiving module | DWA360 alarm module (bit routing VERIFIED-EXECUTED; final-audit park-ckm) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 3 (unused bytes FF) |
| ROM default payload | `FF FF FF` |
| MOST source | `05.00.C20.0` (Vehicle::CConfigDWA) |
| external name | Configuration DWA CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2). |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c)+original_firmware(decompiled HmiMain status handler, status-dec.r.c); 1=Off/2=On is inferred_meaning (checkbox polarity), receiver behaviour not executed |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_DWA_OpticalAck_Unlock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Optical confirmation (set together with field 6 and with 0x3DC fields 2/3) |
| 2 | 2 | CKM_DWA_AcousticAck_Unlock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Acoustic confirmation (set together with field 7) |
| 4 | 2 | CKM_DWA_OpticalAck_LockAlt | 0=NoRequest, 1=Off, 2=On, 3=NoChange | 0..3, no HMI caller writes it (always 0) |
| 6 | 2 | CKM_DWA_AcousticAck_LockAlt | 0=NoRequest, 1=Off, 2=On, 3=NoChange | 0..3, no HMI caller writes it |
| 8 | 2 | CKM_DWA_OpticalAck_Lock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Optical confirmation, second field (lock/unlock pairing not proven) |
| 10 | 2 | CKM_DWA_AcousticAck_Lock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Acoustic confirmation, second field |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- optical confirmation ON: `02 F2 FF` -> serial `tx 3D6 02 F2 FF`  (`python tools/make_payload.py 0x3D6 CKM_DWA_OpticalAck_Unlock=On CKM_DWA_OpticalAck_Lock=On --zero`)
- acoustic confirmation ON: `08 F8 FF` -> serial `tx 3D6 08 F8 FF`  (`python tools/make_payload.py 0x3D6 CKM_DWA_AcousticAck_Unlock=On CKM_DWA_AcousticAck_Lock=On --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3D6` shows them with value tables).
3. `python tools/make_payload.py 0x3D6 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3D6 <bytes>`; use `txp <slot> 3D6 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Receiver DWA360 (alarm). A fields = unlock/disarm, B fields = lock/arm. Bit routing VERIFIED-EXECUTED; the lock/unlock meaning is INFERRED, supported by the DWA arm/disarm code paths and by an exact 6-bit match with the DWA_63 coding layout (QUIT_OPT/AKUST_ENTSCH = A, QUIT_OPT/AKUST_SCHAERF_KLAPPE = B, plain QUIT_OPT/AKUST_SCHAERF = bits 4-7). The CIC sets A and B equal and never writes bits 4-7. The 0x3D7 send routine is called once per accepted frame (call executed; that it transmits 0x3D7 is INFERRED).

### 0x3D8 GW_TX_ConfigRainDeviceSensitivity_3D8

| item | value |
|---|---|
| controls | Rain/light sensor sensitivity CKM. |
| receiving module | RLS260 (and LM460) (park-ckm, tables) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C40.0` (Vehicle::CConfigRainDeviceSensitivity) |
| external name | Configuration RLS CKM [3] <M_ASK/CCC_GW> (external_reference) |
| preconditions | No HMI request builder; the value range comes from the status twin only. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)(RX twin); name external_reference (gist: Configuration RLS CKM) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 3 | CKM_RainSensorSensitivity | 0..7 | 0..7 (RX twin 0x3D9). No HmiMain request builder |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3D8` shows them with value tables).
3. `python tools/make_payload.py 0x3D8 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3D8 <bytes>`; use `txp <slot> 3D8 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3DA GW_TX_ConfigSMFAMode_3DA

| item | value |
|---|---|
| controls | Seat memory: "last seat position" CKM. |
| receiving module | SM6065 seat modules: only the values 1, 2 and 4 are stored; 0x3DB echoes 1/2/4, or 7 when nothing valid is stored (executed) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C50.0` (Vehicle::CConfigSMFAMode) |
| external name | Configuration Memory Positions CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2). Here 1 = off, 2 = on, 4 = coding variant. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); value 4 meaning hypothesis |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 3 | CKM_SeatMemory_LastPosition | 1=Off, 2=On, 4=On_variant(coding flag) | Driver seat memory mode 0..7 (builder rejects >7): last seat position on unlock |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- last seat position ON: `FA FF` -> serial `tx 3DA FA FF`  (`python tools/make_payload.py 0x3DA CKM_SeatMemory_LastPosition=On --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3DA` shows them with value tables).
3. `python tools/make_payload.py 0x3DA Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3DA <bytes>`; use `txp <slot> 3DA <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3DC GW_TX_ConfigLM_3DC

| item | value |
|---|---|
| controls | Light CKM: lock/unlock flash, comfort turn signal (tip blinking), home-light time, daytime running lights. |
| receiving module | LM light module: LM260 executed, LM460 same routing read statically (final-audit park-ckm) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 3 (unused bytes FF) |
| ROM default payload | `FF FF FF` |
| MOST source | `05.00.C35.0` (Vehicle::CConfigLM) |
| external name | Configuration Light CKM [3] <M_ASK/CCC_GW> (external_reference) |
| preconditions | CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2). Home-light time is seconds (HMI shows floor(v/10)*10), 0xFF = not available; daytime lights only with coding variant 20010. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c)+original_firmware(decompiled HmiMain status handler, status-dec.r.c); 1=Off/2=On is inferred_meaning (checkbox polarity), receiver behaviour not executed |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_LM_FlashAck_Unlock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Hazard-light flash confirmation field A (sent with 0x3D6 optical confirm) |
| 2 | 2 | CKM_LM_FlashAck_Lock | 0=NoRequest, 1=Off, 2=On, 3=NoChange | Hazard-light flash confirmation field B |
| 4 | 3 | CKM_LM_TipBlinking | 0=NoRequest, 1=Off, 2=On, 7=NoChange | Comfort turn signal (tip blinking) 3-bit; status handler ignores 0 and 7 |
| 8 | 8 | CKM_LM_HomeLightTime | 255=NotAvailable | Pathway (home) lighting duration in seconds (u8); HMI shows floor(v/10)*10 s, 0xFF = not available. Re-sent unchanged by the other light buttons |
| 16 | 2 | CKM_LM_DaytimeRunningLights | 0=NoRequest, 1=Off, 2=On, 3=NoChange_Invalid | Daytime driving lights (menu shown only with coding variant 20010) |
| 18 | 2 | CKM_LM_HomeLightTime_Valid | 1=TimeValid | 0..3; the home-light gauge sends 1 with the duration |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- flash confirmation ON, home light 40 s: `8A 28 F0` -> serial `tx 3DC 8A 28 F0`  (`python tools/make_payload.py 0x3DC CKM_LM_FlashAck_Unlock=On CKM_LM_FlashAck_Lock=On CKM_LM_HomeLightTime=40 --zero`)  (LM260 ignores the 40 s because bits 18-19 = 0; LM460 re-stores it)
- comfort blinking ON: `A0 28 F0` -> serial `tx 3DC A0 28 F0`  (`python tools/make_payload.py 0x3DC CKM_LM_TipBlinking=On CKM_LM_HomeLightTime=40 --zero`)
- To set a home-light time, send bits 18-19 = 1 (`CKM_LM_HomeLightTime_Valid`), e.g. `80 3C F4` (60 s; options-round recipe, not executed on a car).
- daytime running lights ON: `80 28 F2` -> serial `tx 3DC 80 28 F2`  (`python tools/make_payload.py 0x3DC CKM_LM_DaytimeRunningLights=On CKM_LM_HomeLightTime=40 --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3DC` shows them with value tables).
3. `python tools/make_payload.py 0x3DC Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3DC <bytes>`; use `txp <slot> 3DC <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Receiver LM. b0-1 = flash on unlock, b2-3 = flash on lock (routing executed on LM260, same routing read in LM460; meaning INFERRED from the LM state code and the LM coding byte layout ENTSI 01 / SICH 02 / ZYKL_TIPP_BLK 1C / TAGFAHRLICHT 20). LM260 takes the home-light byte only with bits 18-19 = 1 (`CKM_LM_HomeLightTime_Valid`); LM460 takes it whenever != FF. TipBlinking: 1 = one comfort flash, 2 = three. 0x3DD bits 18-19 always read 1.

### 0x3E0 GW_TX_ConfigALC_3E0

| item | value |
|---|---|
| controls | Adaptive light control (ALC) CKM. |
| receiving module | ALC60 (stores bits 0-2 to EEPROM, echoes them in 0x3E1; meaning unresolved; park-ckm, executed) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C60.0` (Vehicle::CConfigALC) |
| external name | Configuration ALC CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | No HMI request builder. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)(RX twin); name external_reference (gist: Configuration ALC CKM) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 3 | CKM_ALC | 0..7 | 0..7 (RX twin 0x3E1). No HmiMain request builder |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3E0` shows them with value tables).
3. `python tools/make_payload.py 0x3E0 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3E0 <bytes>`; use `txp <slot> 3E0 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3E2 GW_TX_ConfigHK_3E2

| item | value |
|---|---|
| controls | Tailgate opening height in percent (byte0). |
| receiving module | HKL61 (0..100 accepted, >100 ignored, echoed in 0x3E3; park-ckm, executed) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C15.0` (Vehicle::CConfigHK) |
| external name | Configuration Tailgate CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Builder and status decoder reject 101 and above. HMI list item i sends 100 - 20*i. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c)+original_firmware(decompiled HmiMain status handler, status-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | CKM_Tailgate_OpeningHeight | 100=100pct_full | Tailgate (Heckklappe) opening height in percent 0..100 (builder and status decoder reject >100). Menu list index i sends 100-20*i; status shows index (100-v)/20 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- 80 %: `50 FF` -> serial `tx 3E2 50 FF`  (`python tools/make_payload.py 0x3E2 CKM_Tailgate_OpeningHeight=80`)
- 100 %: `64 FF` -> serial `tx 3E2 64 FF`  (`python tools/make_payload.py 0x3E2 CKM_Tailgate_OpeningHeight=100`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3E2` shows them with value tables).
3. `python tools/make_payload.py 0x3E2 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3E2 <bytes>`; use `txp <slot> 3E2 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3F0 GW_TX_ConfigLMExt_3F0

| item | value |
|---|---|
| controls | Extended light CKM: welcome light, high-beam assistant. |
| receiving module | LM460 (static; final-audit park-ckm) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C36.0` (Vehicle::CConfigLMExt) |
| external name | Configuration Light Extended CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | CKM fields: 1 = off, 2 = on, 0 = no request, 3 = no change (inferred_meaning, from the HMI status decoder that ticks a box only on 2). High-beam assistant menu only with variant 10288. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv); meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_LMExt_CorneringLight | 0=NoRequest, 1=Off, 2=On, 3=NoChange | 0..3, no HMI caller writes it |
| 2 | 2 | CKM_LMExt_WelcomeLight | 0=NoRequest, 1=Off, 2=On, 3=NoChange_Invalid | Welcome light |
| 4 | 2 | CKM_LMExt_HighBeamAssist | 0=NoRequest, 1=Off, 2=On, 3=NoChange_Invalid | High-beam assistant (menu only with coding variant 10288) |
| 8 | 3 | CKM_LMExt_AHLMode | 1=Mode0, 2=Mode1, 4=Mode2 | 0..7 (builder rejects >7), no HMI caller writes it |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- welcome light ON: `C8 F8` -> serial `tx 3F0 C8 F8`  (`python tools/make_payload.py 0x3F0 CKM_LMExt_WelcomeLight=On --zero`)
- high-beam assistant ON: `E0 F8` -> serial `tx 3F0 E0 F8`  (`python tools/make_payload.py 0x3F0 CKM_LMExt_HighBeamAssist=On --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3F0` shows them with value tables).
3. `python tools/make_payload.py 0x3F0 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3F0 <bytes>`; use `txp <slot> 3F0 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Receiver LM460 (static): b0-1 cornering light (`CKM_LMExt_CorneringLight`, INFERRED name), b8-10 AHL mode 1/2/4 -> mode 0/1/2 (`CKM_LMExt_AHLMode`, INFERRED name). The HMI writes neither; welcome light and high-beam assistant as before.

### 0x3F4 GW_TX_ConfigTC_3F4

| item | value |
|---|---|
| controls | Load-compartment cover CKM. |
| receiving module | KBM60 body module (handler not located); "load compartment cover" is an EXTERNAL (gist) name, not confirmed by module code |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C37.0` (Vehicle::CConfigTC) |
| external name | Load compartment cover configuration CKM [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | No HMI request builder. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)(RX twin); name external_reference (gist: Load compartment cover configuration CKM) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_TC | 0..3 | 0..3 (RX twin 0x3F5). No HmiMain request builder |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3F4` shows them with value tables).
3. `python tools/make_payload.py 0x3F4 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3F4 <bytes>`; use `txp <slot> 3F4 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3D2 GW_TX_ConfigTLC_3D2

| item | value |
|---|---|
| controls | Lane departure warning (TLC) CKM configuration (meaning INFERRED from the class name ConfigTLC). |
| receiving module | presumably TLC60 lane-departure camera (INFERRED: frame name, and 0x3D2 is the first entry of a 28-entry CAN ID list at 0x0206E6 in TLC60 9181112A, same encoding as its TX list; list bytes VERIFIED-STATIC, final-audit/review/tlc-idlist.txt; its RX role INFERRED; handler not decoded) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C65.0` (Vehicle::CConfigTLC) |
| preconditions | No HMI request builder. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)(RX twin); meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | CKM_TLC_F0 | 0..3 | 0..3 (RX twin 0x3D0 status decoder). No HmiMain request builder for ConfigTLC |
| 2 | 2 | CKM_TLC_F1 | 0..3 | 0..3 (RX twin) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3D2` shows them with value tables).
3. `python tools/make_payload.py 0x3D2 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3D2 <bytes>`; use `txp <slot> 3D2 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x2A4 GW_TX_IgnitionKeyControl_2A4

| item | value |
|---|---|
| controls | Personalisation (ignition-key control). |
| receiving module | Body domain (key personalisation; module not in the evidence) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 4 (unused bytes FF) |
| ROM default payload | `FF FF FF FF` |
| MOST source | `05.00.C85.0` (Vehicle::CIgnitionKeyControl) |
| external name | Operation of personalisation [8] <M_ASK/CCC_GW> (external_reference) |
| preconditions | No HMI request builder; meaning not established. |
| label | original_firmware(gateway table); name external_reference (gist: Operation of personalisation); meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | IgnKeyCtl_ProfileNr | 0=Profile0, 1=Profile1, 2=Profile2, 10=Profile10, 14=Profile14, 15=Invalid_or_Default | IgnitionKeyControl byte1 -> bits 0..3. No HmiMain request builder exists for this class |
| 4 | 2 | IgnKeyCtl_RequestType | 1=Type1_event_flag_set, 2=Type2_event_flag_clear | IgnitionKeyControl byte0 -> bits 4..5 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2A4` shows them with value tables).
3. `python tools/make_payload.py 0x2A4 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2A4 <bytes>`; use `txp <slot> 2A4 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 4. Head-up display

One frame.

### 0x210 GW_TX_ControlHUD_210

| item | value |
|---|---|
| controls | Head-up display operation: byte2 = height, byte1 = info mask, byte0 = brightness/info selection. |
| receiving module | HUD module (MOST FBlock E1; inferred_meaning) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 4 (unused bytes FF) |
| ROM default payload | `FF FF FF FF` |
| MOST source | `E1.00.400.0` (HUDInterface::CControlHUD) |
| external name | HUD operation [7] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Brightness and height tables were not extracted; byte0 brightness-vs-info conflict unresolved. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); field meaning hypothesis |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | HUD_InfoSelect | 255=NoChange |  |
| 8 | 8 | HUD_Brightness | 255=NoChange |  |
| 16 | 8 | HUD_InfoSelect2 | 255=NoChange |  |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x210` shows them with value tables).
3. `python tools/make_payload.py 0x210 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 210 <bytes>`; use `txp <slot> 210 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Treat byte0 as unknown. Inhibit 200 ms.

## 5. Night vision

One frame.

### 0x21C GW_TX_NightVisionControl_21C

| item | value |
|---|---|
| controls | Night-vision operation. |
| receiving module | Night-vision camera (MOST FBlock E2; inferred_meaning) |
| sent | event on MOST change |
| DLC | 4 (unused bytes FF) |
| ROM default payload | `FF FF FF FF` |
| MOST source | `E2.01.660.0` (CameraNightVisionRueko::CNightVisionControl) |
| external name | Night Vision Operation [2] <CCC_GW> (external_reference) |
| preconditions | Request field = 2 is sent when the video start result arrives. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); field meanings hypothesis |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | NV_Request | 2=sent_on_video_start | Night-vision camera control 2-bit field (builder rejects >3). byte2 = 2 when the video start result arrives; bytes3..5 zoom/panning state |
| 2 | 2 | NV_Field3 | 0..3 | Night-vision camera control 2-bit field (builder rejects >3). byte2 = 2 when the video start result arrives; bytes3..5 zoom/panning state |
| 4 | 2 | NV_Field4 | 0..3 | Night-vision camera control 2-bit field (builder rejects >3). byte2 = 2 when the video start result arrives; bytes3..5 zoom/panning state |
| 6 | 2 | NV_Field5 | 0..3 | Night-vision camera control 2-bit field (builder rejects >3). byte2 = 2 when the video start result arrives; bytes3..5 zoom/panning state |
| 8 | 8 | NV_Brightness_Zoom_B0 | 0..255 |  |
| 16 | 8 | NV_Brightness_Zoom_B1 | 0..255 |  |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- video start result: `FE FF FF FF` -> serial `tx 21C FE FF FF FF`  (`python tools/make_payload.py 0x21C NV_Request=2`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x21C` shows them with value tables).
3. `python tools/make_payload.py 0x21C Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 21C <bytes>`; use `txp <slot> 21C <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 6. Cruise control

One frame, GET-only in the HMI.

### 0x331 GW_TX_ClosedLoopSpeedControlCruiseControl_331

| item | value |
|---|---|
| controls | Cruise-control programming. |
| receiving module | Engine/cruise side (not in the evidence) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 5 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF` |
| MOST source | `05.00.700.0` (Vehicle::CClosedLoopSpeedControlCruiseControl) |
| external name | Programming of Cruise Control [2] <M_ASK/CCC_GW> (external_reference) |
| preconditions | The HMI builds only a GET; no SET builder exists, so the field meaning is unknown. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv)(RX twin 0x200); meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | CC_Prog_F6 | 0..15 | 0..15 (RX twin 0x200 status decoder range). HmiMain builds only a GET (08CCBE0C OP=1) for this class: no HMI Set exists |
| 4 | 8 | CC_Prog_V1_Lo | 0..255 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |
| 12 | 4 | CC_Prog_V1_Hi | 0..15 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |
| 16 | 8 | CC_Prog_V2_Lo | 0..255 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |
| 24 | 4 | CC_Prog_V2_Hi | 0..15 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |
| 28 | 8 | CC_Prog_V3_Lo | 0..255 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |
| 36 | 4 | CC_Prog_V3_Hi | 0..15 | part of a 12-bit value (MOST u16 BE, CAN little-endian: low byte then high nibble); same layout as RX twin 0x200 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x331` shows them with value tables).
3. `python tools/make_payload.py 0x331 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 331 <bytes>`; use `txp <slot> 331 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 7. M-Drive

One frame, one field per menu list.

### 0x3CA GW_TX_M_Drive_3CA

| item | value |
|---|---|
| controls | M-Drive configuration, one field per menu list (Servotronic, DSC, SMG, Power, EDC, active seat, HUD, shift lights, reset). |
| receiving module | Drivetrain/chassis modules (not in the evidence; inferred_meaning) |
| sent | event on MOST change |
| DLC | 5 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF` |
| MOST source | `05.00.C70.0` (Vehicle::CM_Drive) |
| external name | Configuration M-Drive [2] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Per-entry values not established. The MFL M button writes MOST byte 2, which is not routed to CAN. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); value meanings per list entry unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 2 | 3 | MDrive_DSC_A | 0..7 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 5 | 3 | MDrive_SMG_A | 0..7 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 8 | 4 | MDrive_DSC_SMG_B | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 12 | 4 | MDrive_Power | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 16 | 4 | MDrive_EDC | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 20 | 4 | MDrive_ActiveSeat | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 24 | 4 | MDrive_HUD | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 28 | 4 | MDrive_ShiftLights | 0..15 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 32 | 3 | MDrive_ResetSubOptions | 0..7 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |
| 35 | 2 | MDrive_Servotronic | 0..3 | M-Drive configuration field (list index stored by the M-Drive menu; each list writes this byte, the others are re-sent from the stored struct) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- all fields 0 (HMI default): `03 00 00 00 E0` -> serial `tx 3CA 03 00 00 00 E0`  (`python tools/make_payload.py 0x3CA  --zero`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3CA` shows them with value tables).
3. `python tools/make_payload.py 0x3CA Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3CA <bytes>`; use `txp <slot> 3CA <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 8. On-board computer and check control

Resets and CC receipt. CHECK CONTROL on K-CAN (checkcontrol round, original_firmware CIC side): the Kombi sends 0x338 (active message: CC ID bytes 0-1, 12-bit status bits 16-27, part index/last bits 32-39, text characters bytes 5-7 with FE = none) and 0x336 (stored-message list: 3 IDs per frame, FFFE = empty, part index/last in byte0). The CIC shows/queues the message (status bits 1-3 list entry, bit 5 popup, bit 6 close popup, bit 4 text) and answers on 0x172. To make the CIC show a CC message from the simulator: send 0x338, e.g. `tx 338 21 00 22 00 00 FE FE FE`, then the list `tx 336 00 21 00 FE FF FE FF`. Kombi side (KOMB60 9197123S executed, final-audit/f2mc): 0x338 is announced once, repeated after 900 ms and then every 1000 ms until the CIC acknowledges it on 0x172; after the receipt it is repeated every 5000 ms while the message is active; when it ends the Kombi sends the same ID once with status 0x001. The 5000 ms rate rests on one executed interval plus the ROM constant. 0x336 is sent when the stored list changes (one part per 50 ms, 3 IDs per part) and restarts at part 0 on a ServiceInquiry. The accompanying gong 0x205 (value 1..4) is repeated every 400 ms for 3 s or until the gong receipt, then value 0. A simulator that plays the Kombi should repeat 0x338 every 1000 ms until it sees the 0x172 receipt. CC ID numbers and texts are not in the evidence.

### 0x2B8 GW_TX_OperationBordcomputer_2B8

| item | value |
|---|---|
| controls | On-board computer: reset average consumption / speed, BC2 reset and auto-reset. |
| receiving module | Instrument cluster (Kombi, MOST FBlock E0; module identity inferred_meaning) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 6 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF` |
| MOST source | `E0.00.505.0` (KombiInterface::COperationBordcomputer) |
| external name | Operation of on-board computer [3] <M_ASK/CCC_GW> (external_reference) |
| preconditions | The reset items send u16 0xFFFE and 12-bit 0xFFE (no value) in the value fields. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | BC_F9 | 14=NoRequest(UI constant) | 0..15 (builder rejects >15) -> CAN bits 0..3; every HMI caller sends 14 |
| 6 | 2 | BC_F4 | 2=UI_constant | 0..3 (builder rejects >3); every HMI caller sends 2 -> CAN bits 6..7 |
| 8 | 8 | BC_Value12_Lo | 0..255 | 12-bit value MOST bytes7..8 (builder rejects >4095) -> CAN bits 8..19; reset callers send 4094 (0xFFE = no value) |
| 16 | 4 | BC_Value12_Hi | 0..15 | high nibble of the 12-bit value |
| 24 | 8 | BC_Value16_Lo | 254=part_of_0xFFFE_NoValue | u16 value MOST bytes5..6 (no range check) -> CAN bits 24..39 little-endian; reset callers send 0xFFFE (= no value); the speed-limit gauge (CStLimitController::o |
| 32 | 8 | BC_Value16_Hi | 0..255 | high byte of the u16 above |
| 40 | 4 | BC_Request | 3=Reset_AvgConsumption, 4=Reset_AvgSpeed, 14=NoRequest | On-board computer 1 request 0..15 (builder rejects >15) -> CAN bits 40..43 |
| 44 | 4 | BC2_Request | 2=Reset_BC2_manual, 3=AutoReset_variant_a, 4=AutoReset_variant_b, 14=NoRequest | Trip computer 2 request 0..15 -> CAN bits 44..47; auto-reset button sends 4 or 3 depending on the current state (on/off assignment not proven) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- reset average speed (recipe): `BE FE FF FE FF E4` -> serial `tx 2B8 BE FE FF FE FF E4`  (`python tools/make_payload.py 0x2B8 BC_F9=14 BC_F4=2 BC_Value12_Lo=0xFE BC_Value12_Hi=0xF BC_Value16_Lo=0xFE BC_Value16_Hi=0xFF BC_Request=Reset_AvgSpeed BC2_Request=NoRequest`)
- reset average consumption (recipe): `BE FE FF FE FF E3` -> serial `tx 2B8 BE FE FF FE FF E3`  (`python tools/make_payload.py 0x2B8 BC_F9=14 BC_F4=2 BC_Value12_Lo=0xFE BC_Value12_Hi=0xF BC_Value16_Lo=0xFE BC_Value16_Hi=0xFF BC_Request=Reset_AvgConsumption BC2_Request=NoRequest`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2B8` shows them with value tables).
3. `python tools/make_payload.py 0x2B8 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2B8 <bytes>`; use `txp <slot> 2B8 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x172 GW_TX_ReceiptInstrumentRequest_172

| item | value |
|---|---|
| controls | Check-control receipt and gong receipt (CIC -> Kombi). Two CIC senders: HmiMain check-control receipts (CC ID, 0x338 status word, Status 2, MessageImmediate 1 = shown/received or 2 = OK/RPA, AudibleInstrument 0) and Root gong receipts for 0x205 values 1-5 and 10-12 (FF FF FF 0F F<requested value>, or F0 if playing failed; VERIFIED-STATIC, sent when the jingle processor reports the result). Receipt to the instrument cluster (MOST E0.00.723). |
| receiving module | Instrument cluster KOMB60. Kombi reaction VERIFIED-EXECUTED (final-audit/f2mc): a receipt with the announced CC ID, bits 28-29 = 2 and one of status bits 1-3 set changes the repetition of 0x338 from 1000 ms to 5000 ms. Byte4 low nibble 1, 2 or 4 is the gong receipt: the Kombi sends 0x205 value 0 and stops its 400 ms gong repetition. Bits 30-31 = 2 only sets an internal "confirmed" flag; the 0x338 repetition reacts the same to `60` and `A0`. |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 5 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF` |
| MOST source | `E0.00.723.0` (KombiInterface::CReceiptInstrumentRequest) |
| external name | Acknowledgement Request Combi [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Byte4 high nibble stays F (ROM default). Parameter names are the original MOST names (Root.elf setter order, parameter index 0..5); the index -> byte binding is INFERRED from declaration order and widths. HmiMain receipts: Status always 2; MessageImmediate 1 = received/shown, 2 = user OK/RPA. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | CC_Receipt_NumberCheckcontrol_Lo | 0..255 | Check-control message ID being acknowledged, low byte (MOST u16 bytes3..4 big-endian -> CAN bits 0..15 little-endian) |
| 8 | 8 | CC_Receipt_NumberCheckcontrol_Hi | 0..255 | Check-control message ID, high byte |
| 16 | 8 | CC_Receipt_DisplayInstrument_Lo | 0..255 | Status word echo, low byte (12 bits 16..27): received 0x338 status, or stored status of the shown message, 0x040 when the popup closes on empty text |
| 24 | 4 | CC_Receipt_DisplayInstrument_Hi | 0..15 | Status word echo, bits 8..11 |
| 28 | 2 | CC_Receipt_Status | 0=Keine_Angabe_NoInformation, 2=HMI_CC_Receipt | Request type 0..3 (builder rejects >3); every HMI caller sends 2 |
| 30 | 2 | CC_Receipt_MessageImmediate | 0=No_current_CC_message, 1=Shown_or_Received, 2=UserConfirmed | Mode: 1 received/shown (0x338 echo, detail focus, popup), 2 user OK or RPA button in the CC detail |
| 32 | 4 | CC_Receipt_AudibleInstrument | 0=None_or_PlayFailed, 1=CCG, 2=DG, 3=IMG_On, 4=IMG_Off, 5=ACC, 8=ReverseGear_On_JapanOnly, 9=ReverseGear_Off, 10=IBRAKE, 11=IMDG_On, 12=IMDG_Off | Flag: every HMI caller passes 0 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- receipt of 0x338 ID 0x0021 status 0x022: `21 00 22 60 F0` -> serial `tx 172 21 00 22 60 F0`  (`python tools/make_payload.py 0x172 CC_Receipt_NumberCheckcontrol_Lo=0x21 CC_Receipt_NumberCheckcontrol_Hi=0 CC_Receipt_DisplayInstrument_Lo=0x22 CC_Receipt_DisplayInstrument_Hi=0 CC_Receipt_Status=HMI_CC_Receipt CC_Receipt_MessageImmediate=Shown_or_Received CC_Receipt_AudibleInstrument=None_or_PlayFailed`)
- gong receipt for a 0x205 CCG request (Root CPJingleDevCtrl; frame composed from the per-field gateway maps, not one executed frame): `FF FF FF 0F F1` -> serial `tx 172 FF FF FF 0F F1`  (`python tools/make_payload.py 0x172 CC_Receipt_NumberCheckcontrol_Lo=0xFF CC_Receipt_NumberCheckcontrol_Hi=0xFF CC_Receipt_DisplayInstrument_Lo=0xFF CC_Receipt_DisplayInstrument_Hi=0xF CC_Receipt_Status=Keine_Angabe_NoInformation CC_Receipt_MessageImmediate=No_current_CC_message CC_Receipt_AudibleInstrument=CCG`)
- user pressed OK on that message: `21 00 22 A0 F0` -> serial `tx 172 21 00 22 A0 F0`  (`python tools/make_payload.py 0x172 CC_Receipt_NumberCheckcontrol_Lo=0x21 CC_Receipt_NumberCheckcontrol_Hi=0 CC_Receipt_DisplayInstrument_Lo=0x22 CC_Receipt_DisplayInstrument_Hi=0 CC_Receipt_Status=HMI_CC_Receipt CC_Receipt_MessageImmediate=UserConfirmed CC_Receipt_AudibleInstrument=None_or_PlayFailed`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x172` shows them with value tables).
3. `python tools/make_payload.py 0x172 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 172 <bytes>`; use `txp <slot> 172 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Event only (gateway hold-off about 50 ms), never cyclic. The real CIC sends it after every 0x338 with (status & 0x00F) != 0 or status bit 0x020 while the popup is visible.

## 9. Chassis / RPA reset / DSC mode

Flat-tyre monitor initialise and DSC request.

### 0x398 GW_TX_ChassisControl_398

| item | value |
|---|---|
| controls | Chassis operation: tyre-pressure (RPA) initialise and DSC mode request. |
| receiving module | DSC (external name "Chassis operation"; module inferred_meaning) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.200.0` (Vehicle::CChassisControl) |
| external name | Chassis operation [14] <M_ASK/CCC_GW> (external_reference) |
| preconditions | DSC-side conditions (speed, KL15) are not in the supplied firmware; hypothesis: standstill, ignition on. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 2 | 2 | ChassisControl_MOSTbyte2 | 0..3 | 0..3 (builder rejects >3); every HMI caller sends 3 |
| 4 | 2 | TyrePressureInit_Request | 0=Idle, 1=Initialise, 3=NoRequest | 0..3; 1 is sent by the tyre-pressure (RPA/RDC) init list confirm, 0 otherwise. Detail: features round (RPA) |
| 8 | 2 | ChassisControl_MOSTbyte5 | 0..3 | 0..3; every HMI caller sends 0 |
| 10 | 3 | DSCMode_Request | 0=DSC_Normal, 1=DSC_Off, 4=DTC, 7=NoRequest | DSC mode request 0..7 (builder rejects >7) |
| 13 | 2 | HDC_Request | 0..3 | HDCControl byte0 -> bits 13..14. No HmiMain request builder for HDCControl |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- RPA initialise (step 1): `DF FC` -> serial `tx 398 DF FC`  (`python tools/make_payload.py 0x398 TyrePressureInit_Request=Initialise DSCMode_Request=NoRequest ChassisControl_MOSTbyte2=3 ChassisControl_MOSTbyte5=0`)
- RPA request reset (step 2): `CF FC` -> serial `tx 398 CF FC`  (`python tools/make_payload.py 0x398 TyrePressureInit_Request=Idle DSCMode_Request=NoRequest ChassisControl_MOSTbyte2=3 ChassisControl_MOSTbyte5=0`)
- DSC off: `CF E4` -> serial `tx 398 CF E4`  (`python tools/make_payload.py 0x398 DSCMode_Request=DSC_Off TyrePressureInit_Request=Idle ChassisControl_MOSTbyte2=3 ChassisControl_MOSTbyte5=0`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x398` shows them with value tables).
3. `python tools/make_payload.py 0x398 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 398 <bytes>`; use `txp <slot> 398 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* RPA recipe from features: send DF FC once; when 0x31D (DSC -> CIC) bits 8-9 < 2 send CF FC (the HMI resets its request). DSC mode: CF E0 normal, CF E4 DSC off, CF F0 DTC.

## 10. Units and language

Broadcast; the HMI only GETs units.

### 0x2F7 GW_TX_CurrentLanguage_2F7

| item | value |
|---|---|
| controls | Language and units broadcast. |
| receiving module | All units that follow language/units (broadcast; inferred_meaning) |
| sent | event on MOST change; inhibit 100.0 ms |
| DLC | 4 (unused bytes FF) |
| ROM default payload | `FF FF FF FF` |
| MOST source | `10.01.200.C` (ManMachineInterface::CCurrentLanguage) |
| external name | Units [10] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Language code table and unit-field meanings are not in the evidence; the HMI only GETs the units. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | HMI_Language | 0=none, 1=de_DE, 2=en_GB, 3=en_US, 4=es_ES, 5=it_IT, 6=fr_FR, 8=nl_NL, 9=ar_XA, 12=ko_KR, 13=ja_JP, 14=ru_RU, 17=pt_PT, 18=pl_PL, 19=el_GR, 20=tr_TR, 21=hu_HU, 23=sv_SE | Current language code u8 (status decoder and Set builder 08BEA958 accept 0..255; code table not found) |
| 8 | 2 | Unit_DateFormat | 0=none, 1=DD.MM.YYYY_day_first, 2=MM.DD.YYYY_month_first, 3=invalid | CurrentUnits field byte2 (status decoder range 0..3). Which unit each field selects is not in the firmware evidence |
| 10 | 2 | Unit_TimeFormat | 0=none, 1=12h, 2=24h, 3=invalid | CurrentUnits field byte3 (status decoder range 0..3). Which unit each field selects is not in the firmware evidence |
| 12 | 2 | Unit_Temperature | 1=Celsius_inferred, 2=Fahrenheit_inferred, 3=invalid | CurrentUnits field byte4 (status decoder range 0..3). Which unit each field selects is not in the firmware evidence |
| 16 | 3 | Unit_Consumption | 1=l_per_100km, 2=mpg, 3=mpg_variant, 4=km_per_l, 7=invalid | CurrentUnits field byte5 (status decoder range 0..7). Which unit each field selects is not in the firmware evidence |
| 19 | 3 | Unit_Fuel | 7=invalid | CurrentUnits field byte6 (status decoder range 0..7). Which unit each field selects is not in the firmware evidence |
| 22 | 2 | Unit_Distance | 0=none, 1=km, 2=miles, 3=invalid | CurrentUnits field byte7 (status decoder range 0..3). Which unit each field selects is not in the firmware evidence |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2F7` shows them with value tables).
3. `python tools/make_payload.py 0x2F7 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2F7 <bytes>`; use `txp <slot> 2F7 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 11. Time and date

Set clock/date.

### 0x39E GW_TX_TimeDate_39E

| item | value |
|---|---|
| controls | Time and date set. |
| receiving module | Instrument cluster (Kombi, MOST FBlock E0; module identity inferred_meaning) |
| sent | event on MOST change; inhibit 200.0 ms |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `E0.00.508.0` (KombiInterface::CTimeDate) |
| external name | Time/Date Operation [1] <M_ASK/CCC_GW> (external_reference) |
| preconditions | The Kombi sets its clock only when the operation nibble (byte7 low nibble, TD_Operation) has bit1 set and is not 0xF. Time (bytes 0-2) and date (bytes 3-6) are checked and stored independently; a group that is FF or out of range is skipped. Ranges: hour 0..23, minute/second 0..59, day 1..days of month, month 1..12, year 2000..2099. VERIFIED-EXECUTED on KOMB60 9197123S (final-audit/f2mc; set executed with operation 2, 3 and byte7 = 02; no set with 0, 1, 4). The value the CIC HMI sends in this nibble is UNRESOLVED on the CIC side. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv); field name external_reference/inferred_meaning (0x2F8 geometry) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | TD_Hour | 0..23 | Hour (Kombi range check) |
| 8 | 8 | TD_Minute | 0..59 | Minute |
| 16 | 8 | TD_Second | 0..59 | Second |
| 24 | 8 | TD_Day | 1..31 | Day of month; 0 or 0xFF = date not set |
| 36 | 4 | TD_Month | 0..15 | TimeDate Set byte6 (builder range 0..15). Name from the same CAN geometry as the 0x2F8 status DATE_TIME |
| 40 | 8 | TD_Year_Lo | 0..255 | TimeDate Set byte8 (builder range u16 b7..8). Name from the same CAN geometry as the 0x2F8 status DATE_TIME |
| 48 | 8 | TD_Year_Hi | 0..255 | TimeDate Set byte7 (builder range u16 b7..8). Name from the same CAN geometry as the 0x2F8 status DATE_TIME |
| 56 | 4 | TD_Operation | 0=NoSet_adjust_path, 2=Set, 15=Ignored | Operation nibble read by the Kombi: bit1 set (and not 15) = set time/date. Executed: 2 sets, 0 does not, 15 is ignored. The value the CIC HMI sends is not established on the CIC side. |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- set 14:35:00 26.11.2026: `0E 23 00 1A BF EA 07 F2` -> serial `tx 39E 0E 23 00 1A BF EA 07 F2`  (`python tools/make_payload.py 0x39E TD_Hour=14 TD_Minute=35 TD_Second=0 TD_Day=26 TD_Month=11 TD_Year_Lo=0xEA TD_Year_Hi=0x07 TD_Operation=2`). Executed Kombi answer: `2F8 0E 23 00 1A BF EA 07 FD` after 41..48 ms. This is the frame the Kombi needs; that the CIC itself sends operation 2 is not established.
- set the time only: `0E 23 00 FF FF FF FF F2` -> Kombi answer `2F8 0E 23 00 FF FF FF FF FD`.
- `0E 23 00 1A BF EA 07 F0` (operation 0, the builder default used by the earlier recipe) does not set an invalid Kombi clock (executed: no 0x2F8, no change; same for F1 and F4). With a valid clock, operation values with bit1 clear take a minute/second sync path (static; it changed nothing in the executed states).

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x39E` shows them with value tables).
3. `python tools/make_payload.py 0x39E Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 39E <bytes>`; use `txp <slot> 39E <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Signal names: TD_Hour, TD_Minute, TD_Second, TD_Day (bytes 0-3), TD_Month, TD_Year_Lo/Hi, TD_Operation (byte7 low nibble). Recipe with a working operation value: 0E 23 00 1A BF EA 07 F2 (final-audit f2mc; operation 0, the earlier recipe, does not set the Kombi clock).

## 12. Condition Based Service

Appointment entry.

### 0x35A GW_TX_TerminCBS_35A

| item | value |
|---|---|
| controls | Condition Based Service appointment (item + gauge value). |
| receiving module | Instrument cluster (Kombi, MOST FBlock E0; module identity inferred_meaning) |
| sent | event on MOST change |
| DLC | 3 (unused bytes FF) |
| ROM default payload | `FF FF FF` |
| MOST source | `E0.00.701.0` (KombiInterface::CTerminCBS) |
| external name | Appointment Condition Based Service [2] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Kombi receiver (VERIFIED-STATIC F9DA9F..F9DAE1 and FA38A7, final-audit/f2mc): the frame is used only when byte0 != FF, byte1 != FF and (byte2 & 15) != 15. byte0 = item, byte1 = year - 2000 (accepted 2000..2099), byte2 low nibble = month (accepted 1..12); the Kombi's stored day number (RAM 04A0) must not be FFFF and the end of that month must lie after it. Executed: `20 06 F0` -> rejected (month 0); `20 1B F6` (June 2027) -> decoded correctly but rejected at the 04A0 check in the emulated state (erased EEPROM). No accepted frame was executed. Which service items 0x20/0x21 are is not established. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); which service 0x20/0x21 are is unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | CBS_Termin_Id_B0 | 0..255 |  |
| 8 | 8 | CBS_Termin_YearMinus2000 | 0..255 | year - 2000 (Kombi accepts 2000..2099; VERIFIED-STATIC, final-audit f2mc) |
| 16 | 4 | CBS_Termin_Month | 0=Rejected, 15=Invalid_frame_ignored | month 1..12 (Kombi range check); u8 in the builder, 4 bits on CAN |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- item 0x20, year byte 6, month 0: `20 06 F0` -> serial `tx 35A 20 06 F0` (`python tools/make_payload.py 0x35A CBS_Termin_Id_B0=0x20 CBS_Termin_YearMinus2000=6 CBS_Termin_Month=0 --zero`); rejected by the Kombi (month 0, VERIFIED-EXECUTED)
- item 0x20, June 2027: `20 1B F6` (`CBS_Termin_Id_B0=0x20 CBS_Termin_YearMinus2000=27 CBS_Termin_Month=6`); correct field layout, accepted only when the Kombi has a stored date before the end of that month; acceptance not executed (UNRESOLVED)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x35A` shows them with value tables).
3. `python tools/make_payload.py 0x35A Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 35A <bytes>`; use `txp <slot> 35A <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 13. Navigation

Layout-only frames: the navigation graph/GPS IDs have no HmiMain proxy.

### 0x278 GW_TX_278

| item | value |
|---|---|
| controls | Navigation data: navigation graph. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF 0F 80 FF FF FF` |
| MOST source | `CC.00.413.0` (no HmiMain class) |
| external name | Navigation graph [3] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavGraph_IdxSeg | 0..255 |  |
| 8 | 8 | NavGraph_IdxFather | 0..255 |  |
| 16 | 7 | NavGraph_Gradient | 0..127 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 23 | 5 | NavGraph_LimitSpeed | 0..31 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 28 | 8 | NavGraph_RadSegment_B0 | 0..255 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 36 | 4 | NavGraph_RadSegment_B1 | 0..15 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 8 | NavGraph_LenSegment | 0..255 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 3 | NavGraph_QuantLanes | 0..7 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 51 | 5 | NavGraph_TypeStreet | 0=TRACK, 1=CALMING_ZONE_2, 2=CALMING_ZONE_1, 3=RESIDENTIAL_2, 4=RESIDENTIAL_1, 5=URBAN_2, 6=URBAN_1, 7=URB_DIV, 8=URB_MWAY, 9=URB_MWAY_DIV, 10=RURAL, 11=RURAL_DIV, 12=HWAY, 13=HWAY_DIV, 14=HWAY_ENTER, 15=HWAY_EXIT, 16=HWAY_ENTER_EXIT, 17=MWAY, 18=MWAY_ENTER, 19=MWAY_EXIT, 20=MWAY_ENTER_EXIT, 21=FERRY, 30=N_A, 31=INVALID | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavGraph_NgsStructure | 0..255 | CC.00.413 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x278` shows them with value tables).
3. `python tools/make_payload.py 0x278 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 278 <bytes>`; use `txp <slot> 278 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x27A GW_TX_27A

| item | value |
|---|---|
| controls | Navigation data: navigation graph synchronisation. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `CC.00.415.0` (no HmiMain class) |
| external name | Synchronisation Navigation Graph [4] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavGraphSync_QuantPacketCount | 0..255 |  |
| 8 | 8 | NavGraphSync_QualCycleCounter | 0..255 |  |
| 16 | 8 | NavGraphSync_Crc16_B0 | 0..255 | CC.00.415 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 24 | 8 | NavGraphSync_Crc16_B1 | 0..255 | CC.00.415 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 32 | 8 | NavGraphSync_DedResyncPackets | 0..255 |  |
| 40 | 8 | NavGraphSync_KillSegment | 0..255 |  |
| 48 | 3 | NavGraphSync_Kill | 0..7 | CC.00.415 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavGraphSync_AuxInfoNav | 0..255 | CC.00.415 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x27A` shows them with value tables).
3. `python tools/make_payload.py 0x27A Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 27A <bytes>`; use `txp <slot> 27A <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x348 GW_TX_348

| item | value |
|---|---|
| controls | Navigation data: navigation graph matching. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `CC.00.416.0` (no HmiMain class) |
| external name | Matching Navigation Graph [4] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavMatch_Heading | 0..255 |  |
| 8 | 8 | NavMatch_Position | 0..255 |  |
| 16 | 8 | NavMatch_IdxSegment | 0..255 |  |
| 24 | 8 | NavMatch_UniqueQual | 0..255 |  |
| 32 | 8 | NavMatch_ErrorXPos | 0..255 |  |
| 40 | 8 | NavMatch_TimeStamp_B0 | 0..255 | CC.00.416 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 8 | NavMatch_TimeStamp_B1 | 0..255 | CC.00.416 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavMatch_Quality | 0..255 | CC.00.416 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x348` shows them with value tables).
3. `python tools/make_payload.py 0x348 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 348 <bytes>`; use `txp <slot> 348 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x34A GW_TX_34A

| item | value |
|---|---|
| controls | Navigation data: navigation GPS 1. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `00 00 00 80 00 00 00 80` |
| MOST source | `CC.00.410.0` (no HmiMain class) |
| external name | Navigation GPS 1 [5] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavGPS1_Longitude_B0 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 8 | 8 | NavGPS1_Longitude_B1 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 16 | 8 | NavGPS1_Longitude_B2 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 24 | 8 | NavGPS1_Longitude_B3 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 32 | 8 | NavGPS1_Latitude_B0 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 8 | NavGPS1_Latitude_B1 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 8 | NavGPS1_Latitude_B2 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavGPS1_Latitude_B3 | 0..255 | CC.00.410 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x34A` shows them with value tables).
3. `python tools/make_payload.py 0x34A Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 34A <bytes>`; use `txp <slot> 34A <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x34C GW_TX_34C

| item | value |
|---|---|
| controls | Navigation data: navigation GPS 2. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `00 80 00 80 FF FF FF FF` |
| MOST source | `CC.00.411.0` (no HmiMain class) |
| external name | Navigation GPS 2 [5] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavGPS2_Height_B0 | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 8 | 8 | NavGPS2_Height_B1 | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 16 | 8 | NavGPS2_Speed_B0 | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 24 | 8 | NavGPS2_Speed_B1 | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 32 | 8 | NavGPS2_Heading | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 8 | NavGPS2_Quality_B0 | 0..255 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 4 | NavGPS2_Quality_B1 | 0..15 | CC.00.411 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x34C` shows them with value tables).
3. `python tools/make_payload.py 0x34C Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 34C <bytes>`; use `txp <slot> 34C <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x34E GW_TX_34E

| item | value |
|---|---|
| controls | Navigation data: navigation system information. |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `CC.00.412.0` (no HmiMain class) |
| external name | Navigation System Information [6] <CCC_GW> (external_reference) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavSysInfo_OpTime_B0 | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 8 | 8 | NavSysInfo_OpTime_B1 | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 16 | 8 | NavSysInfo_OpTime_B2 | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 24 | 8 | NavSysInfo_VerProt | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 32 | 5 | NavSysInfo_VerHW | 0..31 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 37 | 3 | NavSysInfo_SupHW | 0..7 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 5 | NavSysInfo_VerMap | 0..31 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 45 | 3 | NavSysInfo_SupMap | 0..7 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 8 | NavSysInfo_CountryCode_B0 | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavSysInfo_CountryCode_B1 | 0..255 | CC.00.412 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x34E` shows them with value tables).
3. `python tools/make_payload.py 0x34E Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 34E <bytes>`; use `txp <slot> 34E <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3CC GW_TX_3CC

| item | value |
|---|---|
| controls | Navigation data: navigation (CC.00.417). |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 7 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF` |
| MOST source | `CC.00.417.0` (no HmiMain class) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavExtSpeed_ExtIdx | 0..255 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 8 | 3 | NavExtSpeed_VarSpeedSign | 0..7 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 11 | 5 | NavExtSpeed_SpecSpeedLimit | 0..31 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 16 | 8 | NavExtSpeed_SpecSpeedSituation | 0..255 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 24 | 5 | NavExtSpeed_ValPeriodFrom | 0..31 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 32 | 5 | NavExtSpeed_ValPeriodTo | 0..31 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 8 | NavExtSpeed_Radius_B0 | 0..255 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 4 | NavExtSpeed_Radius_B1 | 0..15 | CC.00.417 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3CC` shows them with value tables).
3. `python tools/make_payload.py 0x3CC Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3CC <bytes>`; use `txp <slot> 3CC <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3F7 GW_TX_3F7

| item | value |
|---|---|
| controls | Navigation data: navigation (CC.00.418). |
| receiving module | Whoever consumes the navigation graph on the bus (names are external_reference <CCC_GW>) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `CC.00.418.0` (no HmiMain class) |
| preconditions | No HmiMain proxy or request builder: layout only, no semantics established. Real navigation needs the whole data stream, not one frame. |
| label | original_firmware(gateway table); meaning unknown; GPS_LONG/GPS_LAT external_reference for 0x34A |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | NavExtLane_ExtIdx | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 8 | 4 | NavExtLane_NumOfLanes | 0..15 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 12 | 8 | NavExtLane_LaneInfo1_B0 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 20 | 8 | NavExtLane_LaneInfo1_B1 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 28 | 8 | NavExtLane_LaneInfo1_B2 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 36 | 4 | NavExtLane_LaneInfo1_B3 | 0..15 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 40 | 8 | NavExtLane_LaneInfo2_B0 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 48 | 8 | NavExtLane_LaneInfo2_B1 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |
| 56 | 8 | NavExtLane_LaneInfo2_B2 | 0..255 | CC.00.418 navigation-graph/GPS field (no HmiMain proxy; producer is not the HMI. ADAS navigation-graph server in Second = hypothesis). Layout from the gateway t |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3F7` shows them with value tables).
3. `python tools/make_payload.py 0x3F7 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3F7 <bytes>`; use `txp <slot> 3F7 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x341 GW_TX_MI_MapInfo_341

| item | value |
|---|---|
| controls | Navigation map info (MOST status relayed). |
| receiving module | Navigation consumers (not in the evidence) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `52.00.F00.C` (Navigation::CMI_MapInfo) |
| preconditions | Status from another MOST unit; decoder executed. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | Nav_MapInfo_Lo | 0..255 | MI_MapInfo u16 low byte (status decoder: two u8) |
| 8 | 8 | Nav_MapInfo_Hi | 0..255 | MI_MapInfo u16 high byte |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x341` shows them with value tables).
3. `python tools/make_payload.py 0x341 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 341 <bytes>`; use `txp <slot> 341 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 14. Display / CID / controller / rear-seat entertainment

CID brightness, iDrive controller configuration, RSE heartbeats.

### 0x2CE CIC_CidControl_2CE

| item | value |
|---|---|
| controls | CID (central information display) brightness control. |
| receiving module | CID (module 73; original_firmware per README) |
| sent | event on MOST change; inhibit 100.0 ms | one-shot from power state machine 2F406/2FC5E |
| DLC | 3 (unused bytes FF) |
| ROM default payload | `80 80 FF` (route default; `80 80 C0` is only the power-transition one-shot) |
| MOST source | `6F.00.410.0` (Monitor::CMonitorControl) |
| external name | Monitor control [4] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Also one-shot 80 80 C0 at the power transition (pin P0.4 gate). Brightness is a signed value in byte0. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); receiver CID (CID60 RX table) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | CID_Brightness | -128..127 (signed; HmiMain builder executed: 0x7F accepted, 0x80 rejected, -1 -> FF) | Central display brightness, signed -128..127 (builder accepts any signed byte) |
| 16 | 4 | CID_Ctrl_F4 | 15=NoChange(UI) | 0..15 (builder rejects >15); the brightness caller sends 15 |
| 20 | 2 | CID_Ctrl_F5 | 3=NoChange(UI) | 0..3 (builder rejects >3); the brightness caller sends 3 |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- brightness +10 (recipe): `0A 80 FF` -> serial `tx 2CE 0A 80 FF`  (`python tools/make_payload.py 0x2CE CID_Brightness=10 CID_Ctrl_F4=15 CID_Ctrl_F5=3`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2CE` shows them with value tables).
3. `python tools/make_payload.py 0x2CE Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2CE <bytes>`; use `txp <slot> 2CE <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

*Note:* Event, 100 ms inhibit.

### 0x269 GW_TX_ccsDisplayConfig_269

| item | value |
|---|---|
| controls | Central control system display configuration. |
| receiving module | CID/CON side (inferred_meaning) |
| sent | event on MOST change |
| DLC | 7 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF` |
| MOST source | `E5.01.C31.0` (CentralControlSystem::CccsDisplayConfig) |
| preconditions | Fields not named. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv); field meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 5 | CCS_Disp_F0 | 0..31 | ccsDisplayConfig field 0 (builder range 0..31; no leading handle in this class) |
| 8 | 5 | CCS_Disp_F1 | 0..31 | ccsDisplayConfig field 1 (builder range 0..31; no leading handle in this class) |
| 16 | 6 | CCS_Disp_F2 | 0..63 | ccsDisplayConfig field 2 (builder range 0..63; no leading handle in this class) |
| 24 | 8 | CCS_Disp_F3 | 0..255 | ccsDisplayConfig field 3 (builder range u8; no leading handle in this class) |
| 32 | 4 | CCS_Disp_F4 | 0..15 | ccsDisplayConfig field 4 (builder range 0..15; no leading handle in this class) |
| 36 | 4 | CCS_Disp_F5 | 0..15 | ccsDisplayConfig field 5 (builder range 0..15; no leading handle in this class) |
| 40 | 8 | CCS_Disp_F6F7_B0 | 0..255 |  |
| 48 | 8 | CCS_Disp_F6F7_B1 | 0..255 |  |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x269` shows them with value tables).
3. `python tools/make_payload.py 0x269 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 269 <bytes>`; use `txp <slot> 269 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x273 GW_TX_ccsRotaryEncoderConfig_273

| item | value |
|---|---|
| controls | iDrive controller (ZBE) rotary-encoder configuration. |
| receiving module | ZBE (module 67; original_firmware per README) |
| sent | event on MOST change |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `E5.01.C30.0` (CentralControlSystem::CccsRotaryEncoderConfig) |
| preconditions | Fields not named. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv); field meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 5 | CCS_Rot_F0 | 0..31 | ccsRotaryEncoderConfig field (builder range 0..31); consumed by the ZBE (ZBE RX table) |
| 5 | 3 | CCS_Rot_F3 | 0..7 | ccsRotaryEncoderConfig field (builder range 0..7); consumed by the ZBE (ZBE RX table) |
| 8 | 5 | CCS_Rot_F1 | 0..31 | ccsRotaryEncoderConfig field (builder range 0..31); consumed by the ZBE (ZBE RX table) |
| 16 | 8 | CCS_Rot_F45_Lo | 0..255 | ccsRotaryEncoderConfig field (builder range u16 b4..5 <=4095); consumed by the ZBE (ZBE RX table) |
| 24 | 4 | CCS_Rot_F45_Hi | 0..15 | ccsRotaryEncoderConfig field (builder range high nibble); consumed by the ZBE (ZBE RX table) |
| 32 | 8 | CCS_Rot_F67_Lo | 0..255 | ccsRotaryEncoderConfig field (builder range u16 b6..7); consumed by the ZBE (ZBE RX table) |
| 40 | 8 | CCS_Rot_F67_Hi | 0..255 | ccsRotaryEncoderConfig field (builder range high byte); consumed by the ZBE (ZBE RX table) |
| 48 | 6 | CCS_Rot_F8 | 0..63 | ccsRotaryEncoderConfig field (builder range 0..63); consumed by the ZBE (ZBE RX table) |
| 56 | 8 | CCS_Rot_F2 | 0..255 | ccsRotaryEncoderConfig field (builder range u8 <=255); consumed by the ZBE (ZBE RX table) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x273` shows them with value tables).
3. `python tools/make_payload.py 0x273 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 273 <bytes>`; use `txp <slot> 273 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x1AA GW_TX_ErgoCmd1Effect_1AA

| item | value |
|---|---|
| controls | iDrive controller haptic effect (effect 4 on long press). |
| receiving module | ZBE (module 67; inferred_meaning) |
| sent | event on MOST change; inhibit 50.0 ms |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF 80 FF FF FF FF FF FF` |
| MOST source | `15.03.504.0` (ControlElementsEC::CErgoCmd1Effect) |
| external name | Effect ErgoCommander [10] <M_ASK/CCC_GW> (external_reference) |
| preconditions | Bytes 3..9 not established. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | ZBE_Effect_Id | 4=sent_on_long_press | Haptic/ergo effect selector 0..15 (builder rejects >15) for the iDrive controller (ErgoCommander) |
| 8 | 8 | ZBE_Effect_Params_B0 | 0..255 |  |
| 16 | 8 | ZBE_Effect_Params_B1 | 0..255 |  |
| 24 | 8 | ZBE_Effect_Params_B2 | 0..255 |  |
| 32 | 8 | ZBE_Effect_Params_B3 | 0..255 |  |
| 40 | 8 | ZBE_Effect_Params_B4 | 0..255 |  |
| 48 | 8 | ZBE_Effect_Params_B5 | 0..255 |  |
| 56 | 8 | ZBE_Effect_Params_B6 | 0..255 |  |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- effect 4: `F4 80 FF FF FF FF FF FF` -> serial `tx 1AA F4 80 FF FF FF FF FF FF`  (`python tools/make_payload.py 0x1AA ZBE_Effect_Id=4`)

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x1AA` shows them with value tables).
3. `python tools/make_payload.py 0x1AA Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 1AA <bytes>`; use `txp <slot> 1AA <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x2B9 GW_TX_RSE_Mid_2B9

| item | value |
|---|---|
| controls | Rear-seat entertainment (RSE) mid-console state. |
| receiving module | RSE (not in the evidence) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.610.0` (Vehicle::CRSE_Mid) |
| preconditions | Decoded in OPTIONS.csv, meaning not established. |
| label | original_firmware(HmiMain request builder executed, set-exec.tsv)+original_firmware(decompiled HmiMain UI caller, callers-dec.r.c); meaning hypothesis |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | RSE_Mid | 0=sent_when_state_nonzero, 1=sent_when_state_zero | Rear-seat (RSE Mid) request 0..3 (builder rejects >3); button sends (state==0) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2B9` shows them with value tables).
3. `python tools/make_payload.py 0x2B9 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2B9 <bytes>`; use `txp <slot> 2B9 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x2AE CIC_Cyclic_2AE

| item | value |
|---|---|
| controls | RSE TV/KHI availability heartbeat. |
| receiving module | RSE (not in the evidence) |
| sent | cyclic 10001.2 ms + on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C8A.0` (Vehicle::CRSE_TVKHIAvailability) |
| preconditions | No HmiMain builder; setter Second CPTVMiniAppDevCtrl::setRSE_TVAvailabilityInVehicle (corners round): sent only when RSE Mid is coded and the TV/headphone/amplifier FBlocks are connected, else 0. Cyclic 10001.2 ms plus on change, default FF FF. |
| label | original_firmware(gateway table + Second decompile); value names from log strings, English inferred_meaning |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 2 | RSE_TV_Availability | 0=TV_not_available_switching_not_allowed, 1=TV_available_switching_not_allowed, 2=TV_available_switching_allowed | RSE TV/KHI availability 2-bit, cyclic 10 s. No HmiMain request builder |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2AE` shows them with value tables).
3. `python tools/make_payload.py 0x2AE Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2AE <bytes>`; use `txp <slot> 2AE <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x2DB GW_TX_RSETVSendername_2DB

| item | value |
|---|---|
| controls | RSE TV tuner sender name (MOST status relayed). |
| receiving module | RSE (not in the evidence) |
| sent | event on MOST change; inhibit 100.0 ms |
| DLC | 8 (unused bytes FF) |
| ROM default payload | `FF FF FF FF FF FF FF FF` |
| MOST source | `42.00.C21.C` (TVTuner::CRSETVSendername) |
| preconditions | Status from another MOST unit; decoder executed. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 3 | TV_Sendername_F0 | 0..7 | 0..7 (status decoder rejects >7) |
| 3 | 3 | TV_Sendername_F1 | 0..7 | 0..7 |
| 8 | 8 | TV_Sendername_Text_B0 | 0..255 |  |
| 16 | 8 | TV_Sendername_Text_B1 | 0..255 |  |
| 24 | 8 | TV_Sendername_Text_B2 | 0..255 |  |
| 32 | 8 | TV_Sendername_Text_B3 | 0..255 |  |
| 40 | 8 | TV_Sendername_Text_B4 | 0..255 |  |
| 48 | 8 | TV_Sendername_Text_B5 | 0..255 |  |
| 56 | 8 | TV_Sendername_Text_B6 | 0..255 |  |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x2DB` shows them with value tables).
3. `python tools/make_payload.py 0x2DB Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 2DB <bytes>`; use `txp <slot> 2DB <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x356 CIC_Cyclic_356

| item | value |
|---|---|
| controls | TV screen format (MOST status relayed, cyclic heartbeat). |
| receiving module | RSE / TV tuner side (not in the evidence) |
| sent | cyclic 10001.2 ms + on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `42.00.130.C` (TVTuner::CScreenFormat) |
| preconditions | Cyclic 10001.2 ms plus on change; default FF FF (simulator "hb 1"). |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | TV_ScreenFormat | 0..255 | u8 0..255 (status decoder accepts all), cyclic 10 s |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x356` shows them with value tables).
3. `python tools/make_payload.py 0x356 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 356 <bytes>`; use `txp <slot> 356 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x357 CIC_Cyclic_357

| item | value |
|---|---|
| controls | TV video frequency (MOST status relayed, cyclic heartbeat). |
| receiving module | RSE / TV tuner side (not in the evidence) |
| sent | cyclic 10001.2 ms + on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `42.00.131.C` (TVTuner::CVideoFrequency) |
| preconditions | Cyclic 10001.2 ms plus on change; default FF FF (simulator "hb 1"). |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | TV_VideoFrequency | 0..255 | u8 0..255 (status decoder accepts all), cyclic 10 s |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x357` shows them with value tables).
3. `python tools/make_payload.py 0x357 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 357 <bytes>`; use `txp <slot> 357 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x358 CIC_Cyclic_358

| item | value |
|---|---|
| controls | TV video norm (MOST status relayed, cyclic heartbeat). |
| receiving module | RSE / TV tuner side (not in the evidence) |
| sent | cyclic 10001.2 ms + on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `42.00.132.C` (TVTuner::CVideoNorm) |
| preconditions | Cyclic 10001.2 ms plus on change; default FF FF (simulator "hb 1"). |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 8 | TV_VideoNorm | 0..255 | u8 0..255 (status decoder accepts all), cyclic 10 s |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x358` shows them with value tables).
3. `python tools/make_payload.py 0x358 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 358 <bytes>`; use `txp <slot> 358 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 15. Telematics, phone and remote services

Status relays and the remote door control; no engine remote start exists.

### 0x0C1 GW_TX_AliveCounter_0C1

| item | value |
|---|---|
| controls | Telephone alive counter (FBlock 50). |
| receiving module | Telematics/phone modules (external_reference TEL_JAP/TEL_BPI); KOMBI (KOMB60 RX table, DLC 1, RX timeout 44 s, then fault 0xA554 "Alive Telefon" if its gates are set; corner-hunt/timing-table) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `50.00.1F0.C` (Telephone::CAliveCounter) |
| external name | Alive Counter Phone [3] <TEL_JAP/TEL_BPI> (external_reference) |
| preconditions | Status byte0 must be 0, counter 0..15 (decoder rejects others); gateway mode 1 only. |
| label | original_firmware(HmiMain status decoder executed, semantics/decoders-exec.tsv); name external_reference (gist: Alive Counter Phone) |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | Phone_AliveCounter | 0..15 | Alive counter of the telephone FBlock 50 (status byte1 0..15; status byte0 must be 0, decoder rejects others) |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x0C1` shows them with value tables).
3. `python tools/make_payload.py 0x0C1 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 0C1 <bytes>`; use `txp <slot> 0C1 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x30F GW_TX_ServiceCallTeleservice_30F

| item | value |
|---|---|
| controls | Teleservice call status (TeleX). |
| receiving module | Telematics (not in the evidence) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `DF.01.C09.C` (TeleX::CServiceCallTeleservice) |
| preconditions | Status only; nothing in the CIC sends a request. |
| label | original_firmware(gateway table); meaning unknown |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | TeleX_ServiceCall_b1 | 0..15 | ServiceCallTeleservice status byte1 (4 bits). Status decoder rejects an all-zero payload -> layout not executed |
| 4 | 4 | TeleX_ServiceCall_b10 | 0..15 | ServiceCallTeleservice status byte10 (4 bits). Status decoder rejects an all-zero payload -> layout not executed |
| 8 | 4 | TeleX_ServiceCall_b2 | 0..15 | ServiceCallTeleservice status byte2 (4 bits). Status decoder rejects an all-zero payload -> layout not executed |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x30F` shows them with value tables).
3. `python tools/make_payload.py 0x30F Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 30F <bytes>`; use `txp <slot> 30F <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x313 GW_TX_TeleserviceAutomaticServiceCallStatus_313

| item | value |
|---|---|
| controls | Teleservice / automatic service-call status. |
| receiving module | Telematics (external_reference TEL_BPI) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `DE.00.510.C` (TelematikTCU::CTeleserviceAutomaticServiceCallStatus) |
| external name | Status Service Call Teleservice [3] <TEL_BPI> (external_reference) |
| preconditions | Status only. |
| label | covered by features/FEATURES.json |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 4 | Teleservice_Status_b3 | 0..15 | see features round |
| 4 | 4 | Teleservice_Availability | 0..15 | 0..15 (status decoder) |
| 8 | 4 | Teleservice_Status_b4 | 0..15 | see features round |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: no HMI request builder / status-only, so no value recipe exists in the evidence.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x313` shows them with value tables).
3. `python tools/make_payload.py 0x313 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 313 <bytes>`; use `txp <slot> 313 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

### 0x3A3 GW_TX_RemoteControlDoor_3A3

| item | value |
|---|---|
| controls | Remote door control ("Remote Services Request", external name). |
| receiving module | Body domain (inferred_meaning) |
| sent | event on MOST change |
| DLC | 2 (unused bytes FF) |
| ROM default payload | `FF FF` |
| MOST source | `05.00.C80.0` (Vehicle::CRemoteControlDoor) |
| external name | Remote Services Request [2] <M_ASK/CCC_GW> (external_reference) |
| preconditions | No HmiMain caller; only an external MOST telematics unit could trigger it. Values not established. This is NOT an engine remote start: none exists in the E60 CIC. |
| label | covered by features/FEATURES.json |

| bit (LSB0) | len | signal | values | meaning |
|---|---|---|---|---|
| 0 | 3 | RemoteControlDoor_F2 | 0..7 | see features round (remote services) |
| 3 | 3 | RemoteControlDoor_F3 | 0..7 | see features round |

**Worked examples** (built by `tools/make_payload.py`, so they match the DBC):

- none: see layout; no verified value recipe.

**How to build it**
1. Check the preconditions above.
2. Pick the fields from the layout table (`python tools/make_payload.py --list 0x3A3` shows them with value tables).
3. `python tools/make_payload.py 0x3A3 Signal=value ...` prints the bytes and the serial line (add `--zero` to send 0 = "no request" in untouched fields).
4. Send once with `tx 3A3 <bytes>`; use `txp <slot> 3A3 <period_ms> <bytes>` only if the receiver needs repeats (period unknown unless stated).

## 16. Network management (NM) and diagnostics (mechanisms, not messages)
- **NM 0x4E2 (module 62 gateway), 0x4E7 (CON 67), 0x4F3 (CID 73):** OSEK-style NM, tick 20.0025 ms, alive then ring after 5 ticks, TMax 12 ticks (13 observed from ring TX to the new alive), limp-home repeat 50 ticks, 4 reset cycles (original_firmware, executed; SIMULATOR_SPEC.md sec. 2-5). The CIC (63) has no NM slot. The 127 NM RX rows are the listen range, not messages. 0x4E3/0x5E3 are **not** sent by the E60 CIC (features round). Simulator sleep and wake (sleep indication bit4, acknowledge bit5, TWbs 75 ticks): SIMULATOR_SPEC.md 2.1.
- **Diagnostics:** tester 0x6F1 -> ECU (address byte 62/63/67/73); replies 0x662, 0x663, 0x667, 0x673 (reply ID 0x600+source: 63 executed; 62 source executed but CAN ID 0x662 inferred from static addi 0x600; 67/73 IDs from the ZBE2/CID60 TX tables). ISO-TP framing with FF padding, flow control from the tester, `7F 18 78` pending before `58 00` for 62/63 only, 67/73 answer `58 00` directly (SIMULATOR_SPEC.md sec. 4.2/4.3). Boot IDs 0x789/0x78A. The 227 diagnostic and 29 diagnostic-RX rows are the accepted ID range.
- **Simulator switches:** `n62|n63|n67|n73 0|1`, `nm 0|1` (leave 1 when the car is parked, SIMULATOR_SPEC.md 3), `hb 0|1`, `fault 0|1` (62/63 only), `nr <node> <digits>` (README "How to use" step 3; SIMULATOR_SPEC.md sec. 6a).

## 17. RX: what the CIC receives (94 gateway-mapped IDs)
Direction CAN -> CIC. Meanings are inferred_meaning from the executed HmiMain status classes (`docs/ROUTE_SEMANTICS.csv`, one row per field); names of fields are external_reference where marked there. Use these only as a reading guide when you want the simulator to look at what the car sends; the CIC itself does not need to be stimulated.

| ID | DLC | what the HMI does with it | HmiMain class | trigger |
|---|---|---|---|---|
| 0x0C4 | 7 | Vehicle: steering wheel angle | Vehicle::CSteeringWheelAngle | event (peer ECU) |
| 0x0CE | 8 | Vehicle: wheel speed | Vehicle::CWheelSpeed | event (peer ECU) |
| 0x130 | 5 | Vehicle: clamp status | Vehicle::CClampStatus | event (peer ECU); timeout 300.0 ms -> RO |
| 0x1A0 | 8 | Vehicle: car speed; Vehicle: driving condition; Vehicle: acceleration vehicle; Vehicle: angular velocity (+1 more) | Vehicle::CCarSpeed; Vehicle::CDrivingCondition (+3 more) | event (peer ECU) |
| 0x1A6 | 8 | Vehicle: mileage | Vehicle::CMileage | event (peer ECU) / every reception (latc |
| 0x1B4 | 8 | KombiInterface: unit speed speedometer; Vehicle: hand brake light | KombiInterface::CUnitSpeedSpeedometer; Vehicle::CHandBrakeLight | cyclic 100 ms (after terminal 15 on) (KOMB60 executed, final-audit f2mc) |
| 0x1B8 | 6 | ControlElements: ergo cmd1 slope; ControlElements: ergo cmd1 push; ControlElements: ergo cmd1 push button1; ControlElements: ergo cmd1 push button2 (+1 more) | ControlElementsEC::CErgoCmd1Slope; ControlElementsEC::CErgoCmd1Push (+3 more) | no transmit path found in the ZBE2 9334611A (bounded search); accepted if another controller sends it |
| 0x1C2 | 8 | Vehicle: park-distance (pdc) distance | Vehicle::CPDCDistance | cyclic 2048 ms while PDC active + on change (PDC2 executed; docs/TIMING.csv) |
| 0x1C6 | 4 | Vehicle: park-distance (pdc) acoustic message | Vehicle::CPDCAcousticMessage | cyclic 2048 ms while PDC active + on change (PDC2 executed; docs/TIMING.csv) |
| 0x1D0 | 8 | Vehicle: engine status | Vehicle::CEngineStatus | event (peer ECU) |
| 0x1D6 | 2 | ControlElements: telephone button; ControlElements: audio volume button; ControlElements: search switch1; ControlElements: pttbutton1 (+2 more) | ControlElementsMFL::CTelephoneButton; ControlElementsMFL::CAudioVolumeButton (+4 more) | event (peer ECU) |
| 0x1E7 | 2 | ControlElements: seat heating button driver; ControlElements: seat climate button driver | ControlElementsCL::CSeatHeatingButtonDR; ControlElementsCL::CSeatClimateButtonDR | event (peer ECU) |
| 0x1E8 | 2 | ControlElements: seat heating button passenger; ControlElements: seat climate button passenger | ControlElementsCL::CSeatHeatingButtonPS; ControlElementsCL::CSeatClimateButtonPS | event (peer ECU) |
| 0x1ED | 2 | CANDevices: seat back width button driver | CANDevicesSeatBackWidth::CSeatBackWidthButtonDR | event (peer ECU) |
| 0x1EF | 2 | CANDevices: seat back width button passenger | CANDevicesSeatBackWidth::CSeatBackWidthButtonPS | event (peer ECU) |
| 0x1FE | 3 | Vehicle: crash; Vehicle: emergency call auto trigger | Vehicle::CCrash; Vehicle::CEmergencyCallAutoTrigger | event (peer ECU) |
| 0x200 | 8 | Vehicle: closed loop speed control cruise control | Vehicle::CClosedLoopSpeedControlCruiseControl | event (peer ECU) |
| 0x202 | 2 | Vehicle: dimmer | Vehicle::CDimmer | event (peer ECU) |
| 0x205 | 2 | KombiInterface: audible request instrument | KombiInterface::CAudibleRequestInstrument | event (see check-control paragraph) (KOMB60 executed, final-audit f2mc) |
| 0x211 | 8 | HUDInterface: statushead-up-display | HUDInterface::CStatusHUD | event (peer ECU) |
| 0x21A | 3 | Vehicle: dipped beam; Vehicle: light status | Vehicle::CDippedBeam; Vehicle::CLightStatus | event (peer ECU) |
| 0x21E | 7 | Camera: night vision status | CameraNightVisionRueko::CNightVisionStatus | event (peer ECU) |
| 0x22A | 3 | Climate: seat heating passenger; Climate: seat climate; Climate: seat heating lamination | Climate::CSeatHeatingPS; Climate::CSeatClimate (+1 more) | event (peer ECU) |
| 0x232 | 3 | Climate: seat heating driver; Climate: seat climate; Climate: seat heating lamination | Climate::CSeatHeatingDR; Climate::CSeatClimate (+1 more) | event (peer ECU) |
| 0x237 | 2 | CANDevices: seat back width passenger | CANDevicesSeatBackWidth::CSeatBackWidthPS | event (peer ECU) |
| 0x239 | 2 | CANDevices: seat back width driver | CANDevicesSeatBackWidth::CSeatBackWidthDR | event (peer ECU) |
| 0x23A | 5 | Vehicle: ignition key | Vehicle::CIgnitionKey | event (peer ECU) |
| 0x23B | 2 | Climate: climate feature availability | Climate::CClimateFeatureAvailability | event (peer ECU) |
| 0x23D | 2 | HMIControl FBlock instance 01; FktID 310/311 not registered by CPxyHMIControl; meaning unknown (0x339 is consumed by IHKA: byte0 2-bit fields -> RAM $0173.7/.6, byte1 -> $0184, see ihka/README.md) |  | event (peer ECU) |
| 0x242 | 5 | Climate: acfront; Climate: acfront functions; Climate: residual heat | Climate::CACFront; Climate::CACFrontFunctions (+1 more) | cyclic 10000 ms while KL15 on + 3 x 160 ms per change (IHKB60 executed; docs/TIMING.csv) |
| 0x24A | 2 | Vehicle: park-distance (pdc) status | Vehicle::CPDCStatus | cyclic 2048 ms while KL15 on + on change (PDC2 executed; docs/TIMING.csv) |
| 0x264 | 6 | CentralControlSystem: i drive-controller rotary encoder | CentralControlSystem::CccsRotaryEncoder | event (peer ECU) |
| 0x267 | 6 | CentralControlSystem: i drive-controller push button | CentralControlSystem::CccsPushButton | event; repeats every 100 ms while a key state is non-zero (ZBE2 executed) |
| 0x277 | 4 | CentralControlSystem: i drive-controller rotary encoder config | CentralControlSystem::CccsRotaryEncoderConfig | on request: reply to 0x273 (3 frames at 0/150/310 ms; ZBE2 executed; docs/TIMING.csv) |
| 0x27E | 3 | Vehicle: position foldingtop cabrio status | Vehicle::CPositionFoldingtopCabrioStatus | event (peer ECU) |
| 0x298 | 2 | ControlElements FBlock instance 0x12; FktID 404 not registered by any HmiMain ControlElements proxy; meaning unknown |  | event (peer ECU) |
| 0x29F | 5 | ControlElements: fond commander rc | CEFondCommander::CFondCommanderRC | event (peer ECU) |
| 0x2A6 | 2 | Vehicle: operation wiper switch | Vehicle::COperationWiperSwitch | event (peer ECU) |
| 0x2BA | 5 | KombiInterface: stopwatch | KombiInterface::CStopwatch | event (peer ECU) + KOMBI refresh about every 5000 ms (KOMB60 executed; ms INFERRED; DBC SEND SETTLED line; docs/TIMING.csv) |
| 0x2C0 | 3 | Vehicle: lcdluminance | Vehicle::CLCDLuminance | event (peer ECU); timeout 30003.7 ms ->  |
| 0x2DD | 2 | ManMachineInterface: tune control | ManMachineInterface::CTuneControl | event (peer ECU) |
| 0x2E2 | 3 | Camera: video norm; Camera: video format; Camera: video frequency | CameraNightVisionRueko::CVideoNorm; CameraNightVisionRueko::CVideoFormat (+1 more) | event (peer ECU) |
| 0x2E4 | 2 | Vehicle: trailer status | Vehicle::CTrailerStatus | event (peer ECU) |
| 0x2E6 | 8 | Climate: air condition driver status | Climate::CAirConditionDRStatus | cyclic 10000 ms while KL_R on + 3 x 160 ms per change (IHKB60 executed; docs/TIMING.csv) |
| 0x2EA | 8 | Climate: air condition passenger status | Climate::CAirConditionPSStatus | cyclic 10000 ms while KL_R on + 3 x 160 ms per change (IHKB60 executed; docs/TIMING.csv) |
| 0x2EE | 2 | Climate: air condition add on program cabrio | Climate::CAirConditionAddOnProgramCabrio | cyclic 10000 ms while KL_R on + 3 x 160 ms per change when enabled (docs/TIMING.csv); the basic IHKB60 sends it only with RAM coding bit $206E.5 = 1 (bit set by the harness; coding source not traced) (executed); whether an E60/E61 has the bit is not established |
| 0x2F0 | 2 | Climate: park functions | Climate::CParkFunctions | cyclic 2000 ms while KL15 on + 3 x 160 ms per change or park request (IHKB60 executed; docs/TIMING.csv) |
| 0x2F8 | 8 | KombiInterface: show time date | KombiInterface::CShowTimeDate | cyclic 15000 ms from wake-up (not terminal-15 gated) + on set + on 0x130 terminal-bit change + on minute rollover (static) (KOMB60 executed, final-audit f2mc) |
| 0x2FC | 7 | Vehicle: central-locking (zv) status | Vehicle::CZVStatus | event (peer ECU) |
| 0x300 | 2 | Vehicle: rse_mid | Vehicle::CRSE_Mid | event (peer ECU) |
| 0x304 | 2 | Vehicle: gear box | Vehicle::CGearBox | event (peer ECU) / every reception (latc |
| 0x312 | 2 | KombiInterface: automatic service call trigger; KombiInterface: automatic service call trigger ext | KombiInterface::CAutomaticServiceCallTrigger; KombiInterface::CAutomaticServiceCallTriggerExt | event (peer ECU) |
| 0x31C | 8 | Vehicle: tyre-pressure (rdc) tire warning; Vehicle: tyre-pressure (rdc) status; Vehicle: tyre-pressure (rdc) tire flat; Vehicle: tyre-pressure (rdc) values (+1 more) | Vehicle::CRDCTireWarning; Vehicle::CRDCStatus (+3 more) | event (peer ECU) |
| 0x31D | 2 | Vehicle: tyre-puncture (rpa) status | Vehicle::CRPAStatus | event (peer ECU) |
| 0x326 | 2 | Vehicle: damper (edc-k) status | Vehicle::CEDCKStatus | event (peer ECU) |
| 0x32D | 3 | Vehicle: hill-descent (hdc) status | Vehicle::CHDCStatus | event (peer ECU) |
| 0x330 | 8 | Vehicle: mileage; Vehicle: mileage km; KombiInterface: range tank status | Vehicle::CMileage; Vehicle::CMileageKM (+1 more) | cyclic 10000 ms from wake-up + on change (KOMB60 executed, final-audit f2mc) |
| 0x336 | 7 | KombiInterface: menucheck-control message | KombiInterface::CMenuCCMessage | event (see check-control paragraph) (KOMB60 executed, final-audit f2mc) |
| 0x338 | 8 | KombiInterface: activecheck-control message | KombiInterface::CActiveCCMessage | event (see check-control paragraph) (KOMB60 executed, final-audit f2mc) |
| 0x33A | 5 | Monitor: monitor status front; Monitor: offset brightness front | Monitor::CMonitorStatusFront; Monitor::COffsetBrightnessFront | event: 3 frames 160 ms apart per trigger, no cyclic transmission; answers ServiceInquiry 01 03 3A within 10 ms (executed delays 1, 2 and 8 ms; CID60 executed) |
| 0x35C | 4 | KombiInterface: bordcomputer status | KombiInterface::CBordcomputerStatus | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x35E | 8 | KombiInterface: bordcomputer travel data | KombiInterface::CBordcomputerTravelData | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x360 | 7 | KombiInterface: bordcomputer travel start | KombiInterface::CBordcomputerTravelStart | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x362 | 7 | KombiInterface: bordcomputer average | KombiInterface::CBordcomputerAverage | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x364 | 7 | KombiInterface: bordcomputer arrival | KombiInterface::CBordcomputerArrival | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x366 | 4 | KombiInterface: kombi external display | KombiInterface::CKombiExternalDisplay | cyclic 5000 ms + on change (KOMB60 executed, final-audit f2mc) |
| 0x367 | 7 | KombiInterface: service-interval (bos) external display | KombiInterface::CBOSExternalDisplay | event (peer ECU) |
| 0x380 | 7 | Vehicle: chassis number | Vehicle::CChassisNumber | event (peer ECU) |
| 0x381 | 2 | Vehicle: oil dipstick | Vehicle::COilDipstick | event (peer ECU) |
| 0x388 | 7 | Vehicle: type vehicle; Vehicle: type country | Vehicle::CTypeVehicle; Vehicle::CTypeCountry | event (peer ECU) |
| 0x399 | 6 | Vehicle: m_drive | Vehicle::CM_Drive | event (peer ECU) |
| 0x3A0 | 8 | Vehicle: status vehiclevehicle-centre (fzm) | Vehicle::CStatusVehicleFZM | event (peer ECU) |
| 0x3B0 | 2 | Vehicle: reverse gear | Vehicle::CReverseGear | event (peer ECU) / every reception (latc |
| 0x3B3 | 7 | Vehicle: power consumer; Vehicle: request park consumer; Vehicle: control park consumer | Vehicle::CPowerConsumer; Vehicle::CRequestParkConsumer (+1 more) | event (peer ECU) |
| 0x3BE | 2 | Vehicle: power follow up time | Vehicle::CPowerFollowUpTime | event (peer ECU) |
| 0x3D0 | 2 | Vehicle: config tlc | Vehicle::CConfigTLC | event (peer ECU) |
| 0x3D5 | 2 | Vehicle: configcentral-locking (zv) | Vehicle::CConfigZV | event (peer ECU) |
| 0x3D7 | 3 | Vehicle: configalarm (dwa) | Vehicle::CConfigDWA | event (peer ECU) |
| 0x3D9 | 2 | Vehicle: config rain device sensitivity | Vehicle::CConfigRainDeviceSensitivity | event (peer ECU) |
| 0x3DB | 2 | Vehicle: config smfamode | Vehicle::CConfigSMFAMode | event (peer ECU) |
| 0x3DD | 3 | Vehicle: configlight-module (lm) | Vehicle::CConfigLM | event (peer ECU) |
| 0x3DF | 3 | Climate: config ihka | Climate::CConfigIHKA | event (peer ECU) |
| 0x3E1 | 2 | Vehicle: configadaptive-light (alc) | Vehicle::CConfigALC | event (peer ECU) |
| 0x3E3 | 2 | Vehicle: config hk | Vehicle::CConfigHK | event (peer ECU) |
| 0x3F1 | 2 | Vehicle: configlight-module (lm) ext | Vehicle::CConfigLMExt | event (peer ECU) |
| 0x3F5 | 2 | Vehicle: config tc | Vehicle::CConfigTC | event (peer ECU) |
| 0x59C | 8 | hypothesis: ADAS navigation-graph data for driver-assistance ECUs; Second ELF has CPADASDevCtrl send/onUserBmw_ NavGraph, NavGraphMd, NavGraphSync, NavGraphExtLane, NavGraphExtSpeed, NavGraphMatch, NavCurrSeg, NavXFCD an |  | event (peer ECU) |
| 0x5A1 | 8 | hypothesis: ADAS navigation-graph data for driver-assistance ECUs; Second ELF has CPADASDevCtrl send/onUserBmw_ NavGraph, NavGraphMd, NavGraphSync, NavGraphExtLane, NavGraphExtSpeed, NavGraphMatch, NavCurrSeg, NavXFCD an |  | event (peer ECU) |
| 0x5BD | 8 | Services: service inquiry | Services::CServiceInquiry | event (peer ECU) |
| 0x5C0 | 8 | Services: service inquiry | Services::CServiceInquiry | event (peer ECU) |
| 0x5E0 | 8 | Services: service inquiry; KombiInterface: timer | Services::CServiceInquiry; KombiInterface::CTimer | event, min spacing 20 ms (KOMB60 executed, final-audit f2mc) |
| 0x5E7 | 8 | Services: service inquiry; CentralControlSystem: i drive-controller state; CentralControlSystem: i drive-controller subscriber | Services::CServiceInquiry; CCSVirtualFBlock::CccsState (+1 more) | cyclic 2000 ms from ZBE2 IL start (CON 67; original_firmware IL table) |
| 0x5ED | 8 | Services: service inquiry | Services::CServiceInquiry | event (peer ECU) |
| 0x5EE | 8 | Services: service inquiry | Services::CServiceInquiry | event (peer ECU) |

## 17a. RX: fields decoded in the deepen round (109 fields in 38 IDs)
The names below are in the DBC. Two sources: CIC side (executed HmiMain status decoder + decompiled HMI consumer, `deepen-cic`: CKM status replies 3D5/3D7/3D9/3DB/3DD/3E1/3E3/3F1/3F5 with convention 1 = off, 2 = on, 0/3 ignored, and others) and module side (frames sent by ZBE2 0x264/0x267/0x277/0x5E7, IHKB60 0x242/0x2E6, CID60 0x33A; ZBE/IHKA transmit code executed with the CPU12 interpreter, CID60 later executed in the Kombi/CID round). For 0x1B8 (ZBE) no transmit path was found (bounded search); 0x2EE (basic IHKA) is sent only when RAM coding bit $206E.5 = 1, whose coding source is UNRESOLVED (final-audit/consistency). Open: 0x264 bits 40..47 (gateway maps 40|6 and 46|2, the HMI decoder range check disagrees). Full text: `evidence/claude-audit26/deepen-cic/FIELDS.csv` and `deepen-modules/FIELDS.csv`.

| ID | start/len | DBC name | meaning | values | label |
|---|---|---|---|---|---|
| 0x130 | 2|2 | ClampStatus_ST_KL_15 | HMI: CVehMainController and CVehVehicleCheckController read this field (+0x84): ==1 -> terminal 15 on (torque view refresh / vehicle-check state); other values -> off. |  | original_firmware(decompiled consumer) |
| 0x1A0 | 0|12 | CarSpeed_V_VEH | HMI: CHmiSpeedServer::onCarSpeed compares the raw u16 with two coded thresholds x10 (above upper -> state 2, below lower or 0 -> state 1, hysteresis); CVehVehicleCheckController treats 0 as standstill |  | original_firmware(decompiled consumer) |
| 0x1B4 | 48|7 | ParkingBrakeLight_St | Parking-brake light status (05.00.210 byte0, 7 bits). CParkingBrakeProvider/CHmiSpeedServer test only bits0-1: ==2 -> parking brake set (vehicle counted as parked, together with GearBox==3). 0x7F = no | 127=NotReceived | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 0|8 | PDC_Dist_HL_RearLeft | PDC distance value (05.00.231 byte2, u8 +0x7E) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x55. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 8|8 | PDC_Dist_HML_RearMidLeft | PDC distance value (05.00.231 byte3, u8 +0x7F) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x56. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 16|8 | PDC_Dist_HMR_RearMidRight | PDC distance value (05.00.231 byte4, u8 +0x80) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x57. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 24|8 | PDC_Dist_HR_RearRight | PDC distance value (05.00.231 byte5, u8 +0x81) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x58. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 32|8 | PDC_Dist_VL_FrontLeft | PDC distance value (05.00.231 byte6, u8 +0x82) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x4F. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 40|8 | PDC_Dist_VML_FrontMidLeft | PDC distance value (05.00.231 byte7, u8 +0x83) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x50. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 48|8 | PDC_Dist_VMR_FrontMidRight | PDC distance value (05.00.231 byte8, u8 +0x84) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x51. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1C2 | 56|8 | PDC_Dist_VR_FrontRight | PDC distance value (05.00.231 byte9, u8 +0x85) passed unscaled by CPDCRuekoController::onPDCDistance to data item 0x52. Group: data items 0x55..0x58 (CAN bytes0-3) and 0x4F..0x52 (CAN bytes4-7) are in |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1D6 | 0|2 | MFL_TelephoneButton_St | Steering-wheel telephone button (15.02.400 byte0): on change, when the phone state is none/3/5, the HMI raises key event 0x13 with pressed=(v==1). | 1=Pressed | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x1ED | 0|2 | SeatBackWidthButtonDR_St | Driver backrest-width button (C0.02.C85 byte0): a change 1 -> 0 opens/refreshes the backrest-width popup (pressed=1/released=0 inferred_meaning). |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x211 | 0|8 | HUD_InfoFlagsB_St | HUD info bit field (byte7, +0x8C): 0xFF = no value; bit3 -> a fourth info checkbox ticked; bit1 gates the "all" checkbox. | 255=NoValue | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x211 | 16|2 | HUD_OnOff_St | HUD switch status (E1.00.401 byte4, +0x80): 1 -> HUD off, 2 -> HUD on (CStHUDController state + system notification 0xD), 0/3 ignored. | 1=Off 2=On | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x211 | 24|8 | HUD_InfoFlagsA_St | HUD info bit field (byte6, +0x88): 0xFF = no value; 0 -> the three info checkboxes off; else bit3/bit4/bit5 -> checkbox 1/2/3 ticked, bit1 and bit2 gate the "all" checkbox with option flags. | 0=AllOff 255=NoValue | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x211 | 32|8 | HUD_Gauge1_St | HUD value (byte5, u8 +0x84): 0xFF = no value (keep last); looked up in a 21-entry value->step table and shown on HUD gauge 1. Brightness is a hypothesis (Set side 0x210 byte0 brightness gauge). | 255=NoValue | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x211 | 40|16 | StatusHUD_M3 | MOST E1.00.401 bytes2..3 (u16 +0x7E): not read by CStHUDController::onStatusHUD. |  | original_firmware(decompiled consumer) |
| 0x21E | 0|2 | NightVision_Status_St | Night-vision status (E2.01.661 byte2, +0x80): 2 -> macro key 13 added, 1 -> removed, 0/3 no change (on change only). | 1=MacroKeyOff 2=MacroKeyOn | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x239 | 0|4 | SeatBackWidthDR_Position | Driver backrest-width status (C0.02.C87 byte0): 0..3 shown as position 0..3 in the backrest-width popup, any other value -> 15 (invalid). | 15=Invalid | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x23A | 0|4 | IgnitionKey_KeyNumber | Key identifier (05.00.224 byte2, +0x80, 0..15). CStPIAController::onStatusIgnitionKey selects the personal profile: 0->1, 1->2, 2->3, 10->4, other -> no profile; CHmiICProcUnit stores it on change. | 0=Key1_Profile1 1=Key2_Profile2 2=Key3_Profile3 10=Profile4 | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x23A | 4|4 | IgnitionKey_M3 | MOST 05.00.224 byte3 (+0x84, 0..15): not read by the two IgnitionKey consumers (they read +0x80 only). |  | original_firmware(decompiled consumer) |
| 0x23A | 22|2 | IgnitionKey_M5 | MOST 05.00.224 byte5 (+0x8C, 0..3): not read by the two IgnitionKey consumers. |  | original_firmware(decompiled consumer) |
| 0x23B | 0|8 | ClimateFeatureAvailability | 7 when $8C.0, or $8C.1 together with park heating ($0516.0), park ventilation ($0515.0) or $36.4; else 0 (3C:9E30..9E59). Byte1 has no writer (00). Individual bit meanings not established | 0=None 7=Available | original_firmware (static+executed); bit meanings hypothesis |
| 0x23D | 0|2 | IHKA_CF311_F0 | 1 from 3C:97E3 (bits2-3 -> 0), 0 from 3C:97F2; which one runs on the $34.2/$34.3 events depends on coding $2072.2 | 0 1 | original_firmware (static+executed); configured_capability ( |
| 0x23D | 2|2 | IHKA_CF311_F1 | 1 from 3C:97F2 (bits0-1 -> 0), 0 from 3C:97E3 | 0 1 | original_firmware (static+executed); meaning hypothesis |
| 0x23D | 4|2 | IHKA_CF311_F2 | 1 when the $4B.4 edge (AUTO key per ihka/README) sets AUTO $33.7 and $34 = 3 (3C:8F4E); cleared by 3C:9801 before every 97E3/97F2 update | 0 1 | original_firmware (static+executed); meaning hypothesis |
| 0x23D | 6|2 | IHKA_CF311_F3 | cleared at 3C:8F56 and 3C:9801, no setter -> always 0 | 0 | original_firmware (static) |
| 0x23D | 8|8 | IHKA_CF311_Echo339 | copy of CIC 0x339 byte1 ($0184, ihka/README) made by 3C:97B1 before each 23D update |  | original_firmware (static; 0x339 -> $0184 executed) |
| 0x242 | 2|2 | ACFrontFunctions_MaxAC | 1 when the 3C:9EA0 path sets byte0 bits2-3 (together with A/C bits0-1 = 1): executed 0x25 in the high-coding start state whose 2E6 shows vent 100 / stratification 0 (the MAX_AC signature in ihka/READM | 0=Off 1=MaxAC | original_firmware (static+executed); MAX_AC name inferred_me |
| 0x242 | 6|2 | ResidualHeat_Active | 1 when coding 0x206C.0 = 1 and $36.4 is set (3C:8A19, also sets byte1 bits0-1 = 1), else 0. MOST target is CResidualHeat (71.00.202) | 0=Off 1=Active | original_firmware (static); configured_capability (coding 20 |
| 0x242 | 10|2 | ACFrontFunctions_b4_Always0 | byte1 bits2-3: every writer clears them (3B:99D5, 3C:8A43, 3C:8B0B, 3C:9E7E), no setter in the image -> always 0 | 0 | original_firmware (static+executed) |
| 0x24A | 0|2 | PDC_Status | PDC status (05.00.230 byte0, +0x7C). CPDCRuekoController::onPDCStatus: 1 -> PDC view shown (data item 0x5C=1, view activated), any other value -> 0x5C=0. CMacroKeysController::onPDCStatus: 1 -> macro  | 1=PDC_active 2=PDC_inactive | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x264 | 0|5 | CCS_Rot_SenderId | constant 1 written by builder 0E:62C9 (bits5-7 of the byte keep the IL-init FF = 7). The ZBE accepts 0x273 only when its byte1 bits0-4 = 1, so 1 is the controller's own CCS address | 1=Controller | original_firmware (value, executed); address role inferred_m |
| 0x264 | 8|5 | CCS_Rot_TargetId | subscriber registered for CCS function 0x1E (rotary), from 0E:5C4E; with nothing registered ($2D99=FF after init 0E:5B3C) the value is 0x1D. 0x273 is accepted only when its byte0 bits0-4 equal this va | 0x1D=default_target | original_firmware (executed); target role inferred_meaning |
| 0x264 | 16|8 | CCS_MsgCounter | shared counter $2DA5: 0 until the first confirmed frame, then +1 on every TX confirmation of 264, of a new 267 event and of 5E7; wraps 0xFE -> 1 (0E:5B1E) |  | original_firmware (executed) |
| 0x264 | 24|16 | CCS_Rot_Position | rotary position counter $2E71 (u16, CAN little-endian; HMI decoder reads MOST bytes 3..4 big-endian). Clamped by 0E:727E; preset/limits come from CIC 0x273 (0E:5D2E writes $2E71/$2E7C..$2E81) |  | original_firmware (executed); "step" unit inferred_meaning |
| 0x264 | 40|6 | CCS_Rot_FunctionId | constant 0x1E = CCS function code of the rotary encoder (the same code the ZBE checks in 0x273 byte6 and uses in 267 for the knob push). NOTE: the HMI decoder accepts only 0..3 for MOST byte5 and 0..6 | 0x1E=RotaryEncoder | original_firmware (value, executed); function-code role infe |
| 0x264 | 46|2 | CCS_Rot_Direction | step direction $2E77: 1 -> 1, 2 -> 2, any other value -> 0. Which of 1/2 is clockwise is not established | 0=None 1=Dir1 2=Dir2 | original_firmware (executed); clockwise sense hypothesis |
| 0x267 | 0|5 | CCS_Key_SenderId | constant 1 (controller CCS address; bits5-7 = IL-init residue 7) | 1=Controller | original_firmware (executed); role inferred_meaning |
| 0x267 | 8|5 | CCS_Key_TargetId | subscriber registered for the frame's function code (0E:5C4E); 0x1D when nothing is registered | 0x1D=default_target | original_firmware (executed); role inferred_meaning |
| 0x267 | 16|8 | CCS_Key_Counter | snapshot of the shared counter $2DA5 taken at each new key event ($2DA7); repetitions keep the value |  | original_firmware (executed) |
| 0x267 | 24|4 | CCS_Key_State | state byte of the key/direction record (+0), copied 0..3 unchanged; 0 = released (stops the 100 ms repetition). Meaning of 1/2/3 (press/long/...) not established | 0=Released | original_firmware (executed); names of 1..3 hypothesis |
| 0x267 | 28|4 | CCS_Key_Direction | direction of a tilt record: 1/2/4/8 for records $2E83/$2E8C/$2E95/$2E9E, only when the state is non-zero; 0 for key events. Which physical direction each bit is: not established | 1 2 4 8 = Dir bits | original_firmware (executed); physical directions hypothesis |
| 0x267 | 32|6 | CCS_Key_FunctionId | 0x1E for internal key 0x80 (the knob push, same function code as the rotary encoder), 0x1D for direction events, 0 for the 7 other keys | 0=Keys 0x1D=Directions 0x1E=KnobPush | original_firmware (executed); knob-push name inferred_meanin |
| 0x267 | 40|8 | CCS_Key_Mask | key bit: internal key 04 and 80 -> 0x01, 20 -> 0x02, 40 -> 0x04, 02 -> 0x08, 01 -> 0x10, 10 -> 0x20, 08 -> 0x40; 0 for directions. Physical key names (MENU, BACK, ...) not established |  | original_firmware (executed); key names hypothesis |
| 0x277 | 0|5 | CCS_RotCfg_SenderId | constant 1 (controller CCS address) | 1=Controller | original_firmware (executed); role inferred_meaning |
| 0x277 | 8|5 | CCS_RotCfg_TargetId | subscriber for function 0x1E (0x1D default) | 0x1D=default_target | original_firmware (executed) |
| 0x277 | 13|2 | CCS_RotCfg_Result | $2DAA: 0 = 0x273 accepted (rotary limits/position applied, 5E7 byte4 -> 1), 2 = 0x273 rejected by the validity checks of 0E:5D2E (e.g. all FF), 1 = start value (never sent: 277 only follows a 0x273) | 0=Accepted 1=Init_notSent 2=Rejected | original_firmware (executed) |
| 0x277 | 16|8 | CCS_RotCfg_Echo | echo of 0x273 byte7 (CIC Set MOST E5.01.C30 byte2), stored by 0E:6522 |  | original_firmware (executed); echo/sequence role inferred_me |
| 0x27E | 0|3 | Cabrio_TopPosition_St | Convertible top status (05.00.721 byte0): 2 -> CStClimateController sends AirConditionAddOnProgramCabrio value 2; other values no action. Position meaning of 2 not established. |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x2E6 | 32|2 | AirConditionDR_Flag39_2 | $39.2 (3B:9A27), source of $39.2 not traced |  | original_firmware (static) |
| 0x2E6 | 40|8 | AirConditionDR_Level_061D | $061D: copied from $061E (3C:8AEB), which is loaded from EEPROM 0x3E15+key and forced to 4 when > 9 (3B:95F8) -> range 0..9, default 4. Which setting it is (blower level?) is not established | 0..9 (4=default) | original_firmware (static); meaning hypothesis |
| 0x2E6 | 56|8 | AirConditionDR_b10_Always0 | byte7 ($0C4E): no writer in the image -> 00 (executed frames) | 0 | original_firmware (static+executed) |
| 0x2EA | 56|8 | AirConditionPS_b10_Always0 | byte7 ($0C46): no writer in the image -> 00 (executed frames). byte0 ($0C3F) is set to FF by 3B:99FC, but executed whole-system frames show 00 (unmapped byte) | 0 | original_firmware (static+executed) |
| 0x2F8 | 32|4 | ShowTimeDate_M7 | MOST 05.00.515 byte7 (+0x88, 0..15): not read by CKombiDateTimeProvider or CJNaviRouteInfoController (both read only hour/minute/second/day/month/year). |  | original_firmware(decompiled consumer) |
| 0x2F8 | 40|16 | ShowTimeDate_YEAR | Year, u16 (05.00.515 bytes9..10 BE, +0x8E; CAN Intel). Passed as the 3rd argument with day/month to the date constructor by CKombiDateTimeProvider::onShowTimeDate; the clock is set only when day<32, m |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x2F8 | 56|4 | ShowTimeDate_M2 | MOST 05.00.515 byte2 (+0x80, 0..15): not read by the two ShowTimeDate consumers. |  | original_firmware(decompiled consumer) |
| 0x300 | 0|2 | RSE_Mid_St | Rear-seat entertainment status (05.00.610 byte0): 0 -> CStRearSeatController checkbox off, 1 -> on, 2/3 ignored. | 0=Off 1=On | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x304 | 0|4 | GearBox_Status | Gear status (05.00.228 byte0, +0x7C, 0..15). 2 -> PDC reverse handling (cancel+start reverse-gear timer; timer sets data item 0x5F=1); 3 -> "parked" for CParkingBrakeProvider/CHmiSpeedServer (with par | 2=R_reverse 3=P_park 15=NotReceived | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x31C | 58|2 | RDC_Acknowledge_St | RDC acknowledge (05.00.20C byte0): 0 or 1 -> CVehVehicleCheckController sends CChassisControl(0,3,0,3,0,7) (the 0x398 request with "no request" values per options round); 2/3 nothing. |  | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x33A | 0|3 | CID_Status_01FD | $01FD & 3 (bit2 always 0) | 0..3 | original_firmware (static); meaning not established |
| 0x33A | 3|2 | CID_Status_FF3C60 | FF3C60() & 3 (variant-dependent helper) | 0..3 | original_firmware (static); meaning not established |
| 0x33A | 5|3 | CID_Status_01FF | $01FF & 3 (bit7 always 0) | 0..3 | original_firmware (static); meaning not established |
| 0x33A | 8|2 | CID_Status_037B | $037B = FF: 1 if $037A = 0x55 else 3; $037B >= 0x20: 1; $037B = 0x18: 2; other < 0x20: 3 | 1 2 3 | original_firmware (static); meaning not established |
| 0x33A | 10|4 | CID_VariantFlag | 1 when the variant index $01D6 = 1, else 0 (9151975 block = index 0 -> 0) | 0 1 | original_firmware (static) |
| 0x33A | 14|2 | CID_Status_0461_0 | 1 - $0461.0 (1 when the bit is clear, 0 when set) | 0 1 | original_firmware (static); meaning not established |
| 0x33A | 16|8 | CID_Const81 | constant 0x81 | 0x81 | original_firmware (static) |
| 0x33A | 24|2 | CID_Status_0460_7 | 1 - $0460.7 | 0 1 | original_firmware (static); meaning not established |
| 0x33A | 26|6 | CID_StatusBits_0460 | 0x3F when $0375 != 0 or $0460.7 = 0; otherwise bit0 and bit4 = NOT $0460.1, bit1 = NOT $0460.2, others 0 | 0x3F=invalid | original_firmware (static); meaning not established |
| 0x33A | 32|8 | CID_BrightnessOffset_047A | low byte of $047A written by FF575C (MOST target COffsetBrightnessFront 6F.0x.4F0) |  | original_firmware (static); brightness name inferred_meaning |
| 0x366 | 12|12 | KombiExtDisplay_Value | Value shown by CVehBoardInfoController (E0.00.504 bytes2..3, u16 +0x7E, 12 bits): >4093 ignored; <=4092 formatted as a number into the board-info text; 4093 shows the text without a number. | 4093=NoNumber 4094=Ignored 4095=Ignored | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x3B0 | 0|2 | ReverseGear_Status | Reverse gear status (05.00.22C byte0, +0x7C). CPDCRuekoController: data item 0x5F = (v==2). CPDCController: 2 -> start reverse-gear timer (sets 0x5F=1), 1 -> 0x5F=0, 0/3 only cancel the timer. | 1=NotEngaged 2=Engaged | original_firmware(decoder executed + decompiled HmiMain cons |
| 0x3D5 | 0|2 | CKM_ZV_UnlockMode_St | Unlock mode status (MOST 05.00.C10 byte2, CConfigZV +0x80). HMI radio group: if UnlockTrigger_St==2 (and the comfort-entry item exists) -> comfort-entry item; else if this==2 -> drivers-door item; els | 1=AllDoors 2=DriversDoor | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D5 | 2|2 | CKM_ZV_RelockAfter2Min_St | Relock after 2 min status (byte3, +0x84): checkbox ticked when 2, cleared when 1, 0/3 ignored. Mirrors 0x3D4 bits2-3. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D5 | 4|2 | CKM_ZV_LockAfterDriveOff_St | Lock after drive-off status (byte4, +0x88): checkbox ticked when 2, cleared when 1, 0/3 ignored. Mirrors 0x3D4 bits4-5. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D5 | 6|2 | CKM_ZV_UnlockTrigger_St | Unlock trigger status (byte5, +0x8C): 2 selects the comfort-entry radio item (overrides UnlockMode_St). Mirrors 0x3D4 bits6-7 (Set: comfort-entry button sends 2). | 2=ComfortEntry | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D7 | 0|2 | CKM_DWA_OpticalAck_Unlock_St | Optical confirmation field A (byte2, +0x80). Optical checkbox = (A==2 and B==2); applied only when both are 1 or 2. Same checkbox is also driven by 0x3DD bits0-3. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D7 | 2|2 | CKM_DWA_AcousticAck_Unlock_St | Acoustic confirmation field A (byte3, +0x84). Acoustic checkbox = (A==2 and B==2); applied only when both are 1 or 2. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D7 | 4|2 | CKM_DWA_OpticalAck_LockAlt_St | DWA field byte4 (+0x88), decoder 0..3. Not read by the HMI status handler (meaning unknown). |  | original_firmware(decoder executed; no getter call in FUN_08 |
| 0x3D7 | 6|2 | CKM_DWA_AcousticAck_LockAlt_St | DWA field byte5 (+0x8C), decoder 0..3. Not read by the HMI status handler (meaning unknown). |  | original_firmware(decoder executed; no getter call in FUN_08 |
| 0x3D7 | 8|2 | CKM_DWA_OpticalAck_Lock_St | Optical confirmation field B (byte6, +0x90); see OpticalConfirm_A_St. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D7 | 10|2 | CKM_DWA_AcousticAck_Lock_St | Acoustic confirmation field B (byte7, +0x94); see AcousticConfirm_A_St. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3D9 | 0|3 | CKM_RainSensorSensitivity_St | Rain-sensor sensitivity status 0..7 (decoder rejects >7). Twin of TX 0x3D8; no HmiMain request builder and no consumer symbol. |  | original_firmware(decoder range executed); name external_ref |
| 0x3DB | 0|3 | CKM_SeatMemory_LastPosition_St | Last seat position status (+0x7C): 0 and 7 ignored; checkbox = (v==2), or (v==4) when the controller variant flag is set. Mirrors 0x3DA. | 1=Off 2=On 4=On_variant 7=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 0|2 | CKM_LM_FlashAck_Unlock_St | Hazard flash on lock/unlock field A (byte2, +0x80). CStDoorLockingController::onConfigLM: optical-confirmation checkbox (same widget as 0x3D7 optical) = (A==2 and B==2); applied only when both are 1 o | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 2|2 | CKM_LM_FlashAck_Lock_St | Hazard flash field B (byte3, +0x84); see FlashOnLockUnlock_A_St. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 4|3 | CKM_LM_TipBlinking_St | Comfort turn signal status (byte4, +0x88, 3 bits): 0 and 7 ignored; checkbox ticked when 2. | 0=NoValue_ignored 1=Off 2=On 7=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 8|8 | CKM_LM_HomeLightTime_St | Home (pathway) light duration status (byte5, u8 +0x8C): 0xFF = no value (HMI keeps the last value); gauge shows floor(v/10)*10. | 255=NoValue | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 16|2 | CKM_LM_DaytimeRunningLights_St | Daytime running lights status (byte6, +0x90): only evaluated with coding variant 20010; checkbox ticked when 2, 0/3 ignored. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3DD | 18|2 | CKM_LM_HomeLightActive_St | Home-light flag status (byte7, +0x94): read by onConfigLM (getter 08cd0260) but the value is not used in the decompiled handler. |  | original_firmware(decoder executed; getter called, result un |
| 0x3DF | 0|2 | ConfigIHKA_F2 | written as 3 by the IHKA packer 3C:A4B6 (park-ckm, executed); IL-init value 3 (high coding), 0 (basic) | 3 | original_firmware (static+executed) |
| 0x3DF | 2|2 | ConfigIHKA_F3 | written as 3 by the IHKA packer 3C:A4B6 (park-ckm, executed); IL-init value 3 (high coding) | 3 | original_firmware (static+executed) |
| 0x3DF | 4|2 | IHKA_ClimateStyle_Soft_St | $0615.1 + 1 (3B:98BA): 1 = off, 2 = on (CKM convention). Set by CIC 0x3DE bits4-5 (executed 0x20 -> 2); stored per key in EEPROM (3B:98E7) | 1=Off 2=On | original_firmware (static+executed); function name not estab |
| 0x3DF | 6|2 | IHKA_ClimateStyle_Intensive_St | $0615.0 + 1 (3B:98D1): 1 = off, 2 = on. Set by CIC 0x3DE bits6-7 (executed 0x80 -> 2) | 1=Off 2=On | original_firmware (static+executed); function name not estab |
| 0x3DF | 8|3 | IHKA_BlowerOffset_St | written by the IHKA packer 3C:A4B6 from $0616 bits0-1 (0 -> 1, else value x 2; park-ckm, executed); IL-init 0x39 & 7 = 1 | 1 | original_firmware (executed) |
| 0x3DF | 11|4 | IHKA_TempOffset_St | written by the IHKA packer 3C:A4B6 from $0616 bits2-4 (0..3 -> 7..10, 4 -> 15, 5/6/7 -> 6/5/4; park-ckm, executed); IL-init (0x39 >> 3) & 15 = 7 | 7 | original_firmware (executed) |
| 0x3DF | 16|2 | ConfigIHKA_F8 | no writer: 0 | 0 | original_firmware (executed) |
| 0x3E1 | 0|3 | CKM_ALC_St | Adaptive light control CKM status 0..7 (decoder rejects >7). Twin of TX 0x3E0; no request builder and no consumer symbol. |  | original_firmware(decoder range executed); name external_ref |
| 0x3E3 | 0|8 | CKM_Tailgate_OpeningHeight_St | Tailgate opening height status in percent 0..100 (decoder rejects >100). CStBackdoorAngleController::onStatusConfigHK selects list index (100-v)/20 (data item 139). |  | original_firmware(decoder executed + decompiled onStatusConf |
| 0x3F1 | 0|2 | CKM_LMExt_CorneringLight_St | Light-extended field byte2 (+0x80), decoder 0..3. Not read by onConfigLMExt (meaning unknown). |  | original_firmware(decoder executed; not read) |
| 0x3F1 | 2|2 | CKM_LMExt_WelcomeLight_St | Welcome light status (byte3, +0x84): checkbox ticked when 2, 0/3 ignored. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3F1 | 4|2 | CKM_LMExt_HighBeamAssist_St | High-beam assistant status (byte5, +0x8C): only with coding variant 10288; checkbox ticked when 2, 0/3 ignored. | 0=NoValue_ignored 1=Off 2=On 3=Invalid_ignored | original_firmware(decoder executed + decompiled CStDoorLocki |
| 0x3F1 | 8|3 | CKM_LMExt_AHLMode_St | Light-extended field byte4 (+0x88), decoder 0..7. Not read by onConfigLMExt (meaning unknown). |  | original_firmware(decoder executed; not read) |
| 0x3F5 | 0|2 | CKM_TC_St | Load-compartment-cover CKM status 0..3 (decoder rejects >3). Twin of TX 0x3F4; no request builder and no consumer symbol. |  | original_firmware(decoder range executed); name external_ref |
| 0x5E7 | 8|5 | CCS_State_SenderId | constant 1 | 1=Controller | original_firmware (executed) |
| 0x5E7 | 16|5 | CCS_State_Value_2D9A | $2D9A = 0x1E (set at init 0E:5B3C, not changed in any executed run); meaning not established |  | original_firmware (executed); meaning hypothesis |
| 0x5E7 | 24|8 | CCS_MsgCounter | shared counter $2DA5 (see 0x264 byte2) |  | original_firmware (executed) |
| 0x5E7 | 32|8 | CCS_State_Config | $2DB5: 6 after start, 1 after the first accepted 0x273 (0E:652A). Inferred: 6 = rotary encoder not yet configured by the HMI, 1 = configured | 1=Configured 6=NotConfigured | original_firmware (executed); names inferred_meaning |

## 17b. RX: trip computer, seat status and distance words (35 fields in 8 IDs, deepen-tiny round)
Source: gateway mapping (E60_MAPPINGS) -> executed HmiMain decoder -> decompiled CVehBoardComputer2Controller / CVehBoardInfoController / CStSeatHeatingController / CStPopupSeatHeatingController (`evidence/claude-audit26/deepen-tiny/FIELDS.csv`). All frames are RX; the KOMBI sends 0x35C-0x366 every 5000 ms plus on change (KOMB60 executed in final-audit/f2mc, ms INFERRED), 0x1A6 comes from the DSC and 0x22A/0x232 from the seat module (periods not established). In the 12-bit average/duration fields 4093 prints a placeholder and 4094/4095 are ignored (bytes: 253 / 254-255). The two Average sets are shown by two different HMI controllers. Not established: which memory (since start / since reset) each set is, the distance scale of 0x35E, the physical meaning of 0x1A6 and of "lamination", and any consumer of 0x35C/0x364. Names tagged hypothesis (hours/minutes, hour/minute) are inferred_meaning only.

| ID | start/len | DBC name | scale / values | label |
|---|---|---|---|---|
| 0x362 | 0/12 | BC_AvgSpeed_Info | x0.1 (km/h or mph) | original_firmware; meaning inferred_meaning |
| 0x362 | 12/12 | BC_AvgConsumption_Info | x0.1 (selected consumption unit) | original_firmware; meaning inferred_meaning |
| 0x362 | 24/12 | BC_AvgSpeed_Comp2 | x0.1 (km/h or mph) | original_firmware; meaning inferred_meaning |
| 0x362 | 36/12 | BC_AvgConsumption_Comp2 | x0.1 (selected consumption unit) | original_firmware; meaning inferred_meaning |
| 0x362 | 48/2 | BC_Average_F48_2b | CLOSE-FIELDS CLOSED: Distance/speed unit indicator: KOMBI distance-unit bit of the active key profile (2CB5 low nibble, FCAE4B, from table 2CAD + 2*key, FCAB07) + 1, or 0 while flag 2CB8.3 is set (avg-speed builders FC820... | original_firmware |
| 0x362 | 50/3 | BC_Average_F50_3b | CLOSE-FIELDS CLOSED: Consumption unit indicator: KOMBI consumption-unit code of the active key profile (FCAE40 = 2CB5 high nibble) + 1, or 0 while flag 2CB8.2 is set (avg-consumption builders FC7F22 FC810C..FC812C and FCA... | original_firmware |
| 0x35E | 0/12 | BC_TravelData_Hours | raw (hours, inferred) | original_firmware; meaning inferred_meaning |
| 0x35E | 16/8 | BC_TravelData_Minutes | raw (minutes, inferred) | original_firmware; meaning inferred_meaning |
| 0x35E | 24/16 | BC_TravelData_Distance | CLOSE-FIELDS PARTLY: Producer FC96EE: 32-bit accumulator 2C80 divided by 10 (FCCD35) when the distance-unit bit (FCAE4B) is 0, or FC8E95(2C80)/10 (a x/67 and x%67 x 50000 conversion) when it is 1; FFFD while 2C9B.4 or 2C9... | original_firmware; meaning inferred_meaning |
| 0x35E | 40/16 | BC_TravelData_F40_16 | CLOSE-FIELDS PARTLY: Producer FC96EE: signed word 2C76, limited below at -5999 (0xE891) when the distance-unit bit is 1 or -9999 (0xD8F1) when it is 0; on limiting it also sets 2C88 = FFFE (FC97E8..FC981E). A signed dista... | original_firmware |
| 0x360 | 0/8 | BC_TravelStart_Hour | raw (hour, hypothesis) | original_firmware; meaning inferred_meaning |
| 0x360 | 8/8 | BC_TravelStart_Minute | raw (minute, hypothesis) | original_firmware; meaning inferred_meaning |
| 0x360 | 24/8 | BC_TravelStart_F24_8 | CLOSE-FIELDS CLOSED: Travel-start day of month 1..31. FC9A80 copies the KOMBI clock (FAA9E7: RAM 2B77..2B7D hour, minute, second, day, month, year LE) to 2C4E..2C54 when every byte is valid; builder FC96EE sends byte0 hou... | original_firmware |
| 0x360 | 36/4 | BC_TravelStart_F36_4 | CLOSE-FIELDS CLOSED: Travel-start month 1..12 (2C52, copied from the KOMBI clock month 2B7B; see BC_TravelStart_F24_8). Reset value 13 (FC9A63). | original_firmware |
| 0x360 | 40/16 | BC_TravelStart_F40_16 | CLOSE-FIELDS CLOSED: Travel-start year, little-endian (2C53/2C54 = clock year 2B7C/2B7D; the KOMBI clock accepts 2000..2099 on 0x39E). Reset value 0xFFFD (FC9A67/FC9A6C). | original_firmware |
| 0x364 | 0/8 | BC_Arrival_F0_8 | raw x1 | original_firmware |
| 0x364 | 8/8 | BC_Arrival_F8_8 | raw x1 | original_firmware |
| 0x364 | 24/8 | BC_Arrival_F24_8 | raw x1 | original_firmware |
| 0x364 | 36/4 | BC_Arrival_F36_4 | raw x1 | original_firmware |
| 0x364 | 40/16 | BC_Arrival_F40_16 | raw x1 | original_firmware |
| 0x35C | 4/2 | BC_Status_F4_2b | raw x1 | original_firmware |
| 0x35C | 8/2 | BC_Status_F8_2b | raw x1 | original_firmware |
| 0x35C | 10/2 | BC_Status_F10_2b | raw x1 | original_firmware |
| 0x35C | 12/12 | BC_Status_F12_12b | raw x1 | original_firmware |
| 0x35C | 24/8 | BC_Status_F24_8 | raw x1 | original_firmware |
| 0x232 | 4/4 | SeatHeating_DR_Level | level 0..3 | original_firmware |
| 0x22A | 4/4 | SeatHeating_PS_Level | level 0..3 | original_firmware |
| 0x232 | 8/4 | SeatClimate_DR_Level | level 0..3 | original_firmware; meaning inferred_meaning |
| 0x22A | 8/4 | SeatClimate_PS_Level | level 0..3 | original_firmware; meaning inferred_meaning |
| 0x232 | 16/4 | SeatHeatingLamination_DR_Value | raw 0..7 effective | original_firmware; meaning inferred_meaning |
| 0x22A | 16/4 | SeatHeatingLamination_PS_Value | raw 0..7 effective | original_firmware; meaning inferred_meaning |
| 0x1A6 | 0/16 | Distance_Word_A | raw u16 | original_firmware |
| 0x1A6 | 16/16 | Distance_Word_B | raw u16 | original_firmware |
| 0x1A6 | 32/16 | Distance_Word_C | raw u16 | original_firmware |
| 0x1A6 | 48/12 | Distance_Word_D_12b | raw 12 bit | original_firmware |

## 17c. RX and partly-TX generic fields (deepen-rest round, 147 fields)
Source: `evidence/claude-audit26/deepen-rest/FIELDS.csv` (gateway mapping -> executed HmiMain decoder -> decompiled HMI consumer where one exists; TX fields from the options round / module firmware results). 48 renamed, 99 keep their name with a comment (`meaning not established: <what was checked>` where nothing was found). Byte-wise meaningful fields (nav GPS bytes, text characters, NM, diagnostic, mux, boot, 228 bytes) keep their names and their existing comments.

| ID | start/len | DBC name | meaning (short) | values | label |
|---|---|---|---|---|---|
| 0x1D6 | 2/2 | MFL_AudioVolumeButton_St | MFL audio volume button state (MOST 15.02.401 byte 2 -> +0x80, 0..3). CTerminalUIVolumeControlHelper::onAudioVolumeButtonMFL: 2 = clears the helper ti... | 1=State1_traced 2=State2_ends_hold 3=Not_handled | original_firmware; meaning inferred_meaning/not established |
| 0x1D6 | 4/2 | MFL_SearchSwitch1_St | MFL search/skip switch (MOST 15.02.511 byte 0 -> +0x7C, 0..3). CMainMenuSkipButtonController::onSearchSwitch1: 0 = released (ends a long press), 1 and... | 0=Released_inferred 1=Direction1 2=Direction2 3=Not_handled | original_firmware; meaning inferred_meaning/not established |
| 0x1D6 | 8/2 | MFL_PTTButton1_St | MFL push-to-talk button (MOST 15.02.512 byte 0 -> +0x7C, 0..3). CStUnitsController::onPTTButton1: value 1 = pressed -> voice-activation action (furthe... | 1=Pressed 3=No_value_default | original_firmware; meaning inferred_meaning/not established |
| 0x1D6 | 12/2 | MFL_SpecialFunctionButton_St | MFL special-function button state (MOST 15.02.513 byte 0 -> +0x7C, 0..3). CICControlElementsMFLController::onSpecialFunctionButtonStatus posts HMI key... | 1=Pressed 3=Ignored_by_speech_filter | original_firmware; meaning inferred_meaning/not established |
| 0x1D6 | 14/2 | MFL_SpecialFunctionButton2_St | MFL special-function button 2 state (MOST 15.02.516 byte 0 -> +0x7C, 0..3). CSpeechActivationFilter::onSpecialFunctionButton2Status: every value excep... | 3=Ignored_by_speech_filter | original_firmware; meaning inferred_meaning/not established |
| 0x1E7 | 0/2 | SeatHeatingButtonDR_St | State of the driver seat heating button (MOST 15.0B.56C), byte 0, decoder 0..3. No HmiMain consumer symbol (dynsym search); the seat popup reacts to t... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1E7 | 2/2 | SeatClimateButtonDR_St | State of the driver seat climate button (15.0B.56A), byte 0, decoder 0..3. No HmiMain consumer symbol (dynsym search); the seat popup reacts to the le... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1E8 | 0/2 | SeatHeatingButtonPS_St | State of the passenger seat heating button (15.0B.56D), byte 0, decoder 0..3. No HmiMain consumer symbol (dynsym search); the seat popup reacts to the... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1E8 | 2/2 | SeatClimateButtonPS_St | State of the passenger seat climate button (15.0B.56B), byte 0, decoder 0..3. No HmiMain consumer symbol (dynsym search); the seat popup reacts to the... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1EF | 0/2 | SeatBackWidthButtonPS_St | Passenger backrest-width button (MOST C0.02.C86 byte 0 -> +0x7C, 0..3). CStAlbvPopupController::onSeatBackWidthButtonPS: a change from 1 to 0 opens th... | 0=Released_inferred 1=Pressed_inferred | original_firmware; meaning inferred_meaning/not established |
| 0x237 | 0/4 | SeatBackWidthPS_Position | Passenger backrest width position (MOST C0.02.C88 byte 0 -> +0x7C, decoder 0..15). CStAlbvPopupController::onSeatBackWidthPS: 0..3 = position shown in... | 0=Pos0 1=Pos1 2=Pos2 3=Pos3 15=Invalid | original_firmware; meaning inferred_meaning/not established |
| 0x1FE | 0/4 | Crash_Status | Crash status (MOST 05.00.22A byte 0, decoder 0..15). No HmiMain consumer symbol. Value coding not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x1FE | 22/2 | EmergencyCallAutoTrigger_St | Emergency-call auto-trigger (MOST 05.00.C99 byte 0, decoder 0..3). No consumer for this property (CMainMenuPhoneController::onEmergencyCallStatus read... |  | original_firmware; meaning inferred_meaning/not established |
| 0x202 | 0/8 | Dimmer_Value | Dimmer (illumination) value, u8 0..255 (MOST 05.00.222 byte 0). No HmiMain consumer symbol found. Scale and direction not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x205 | 0/4 | KOMBI_GongRequest | Audible request of the instrument cluster, decoder 0..15 (MOST E0.00.722 byte 0). No HmiMain consumer symbol; values decoded from Root.elf (chapter 17e). |  | original_firmware; meaning inferred_meaning/not established |
| 0x2A6 | 0/8 | WiperSwitch_Operation | Wiper switch operation, u8 0..255 (MOST 05.00.702 byte 0); only the generic TSimpleProperty::onEvent exists, no application handler. Value coding not ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2E4 | 0/2 | Trailer_Status | Trailer status, decoder 0..3 (MOST 05.00.C90 byte 0). No HmiMain consumer symbol. Value coding not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x2FC | 0/4 | CentralLocking_Status | Central-locking (ZV) status, decoder 0..15 (MOST 05.00.C82 byte 0). No HmiMain consumer symbol (CStDoorLockingController only has the CKM handlers onC... |  | original_firmware; meaning inferred_meaning/not established |
| 0x312 | 0/2 | ServiceCall_AutoTrigger_St | CLOSE-FIELDS PARTLY: KOMBI side: handle 19, event only (no cyclic entry; event group 31, inhibit 120 ms, final-audit/f2mc kombi-tx.csv). No direct-address writer of the buffer 03D4 exists, and no executed run sent 0x312. |  | original_firmware; meaning inferred_meaning/not established |
| 0x312 | 2/2 | ServiceCall_AutoTriggerExt_St | CLOSE-FIELDS PARTLY: KOMBI side: see ServiceCall_AutoTrigger_St (handle 19, event only, buffer 03D4 byte0 bits2-3). |  | original_firmware; meaning inferred_meaning/not established |
| 0x326 | 0/3 | EDCK_Status | Damper control (EDC-K) status, decoder 0..7 (MOST 05.00.201 byte 0). No HmiMain consumer symbol. Value coding not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 0/5 | RDC_TireWarning_St | Tyre-pressure (RDC) tyre warning, decoder 0..31 (MOST 05.00.20A byte 0). No HmiMain handler symbol for this property. Value coding not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 5/3 | RDC_Status_St | Tyre-pressure (RDC) system status, decoder 0..7 (MOST 05.00.206 byte 0 -> +0x7C). CVehVehicleCheckController::onRDCStatus only resets an internal fiel... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 8/5 | RDC_TireFlat_St | Tyre-pressure (RDC) flat-tyre indication, decoder 0..31 (MOST 05.00.20B byte 0 -> +0x7C). CVehVehicleCheckController::onRDCTireFlat only resets an int... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2E2 | 0/8 | Video_Norm | Video norm (MOST E2.01.132 byte 0, u8). CMultimediaVideoPlayerController::onVideoNorm stores the integer and forwards it to its video items; the code-... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2E2 | 8/8 | Video_Format | Video format (MOST E2.01.135 byte 0, u8). CMultimediaVideoPlayerController::onVideoFormat stores the integer and forwards it; the code-to-format mappi... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2E2 | 16/8 | Video_Frequency | Video frequency (MOST E2.01.131 byte 0, u8). CMultimediaVideoPlayerController::onVideoFrequency stores the integer; the Hz mapping is not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x398 | 13/2 | HDC_Request | Hill-descent control request (MOST 05.00.260 control property byte 0 -> CAN bits 13..14). Name external_reference (gist TX name). Control-only: the Hm... |  | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 6/2 | FondCommander_SkipSwitch_St | Rear-compartment commander skip switch (MOST 15.06.700 byte 5 -> +0x8C, 0..3). CMainMenuSkipButtonController::onFondCommanderRCStatus: 1 and 2 = start... | 0=Released_inferred 1=Direction1 2=Direction2 3=Not_handled | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 12/2 | FondCommander_Key8_St | Rear commander key (byte 6 -> +0x90, 0..3): value 2 posts a press+release of HMI key 8 (CMainMenuFondController::onFondCommanderRC). Other values do n... | 2=KeyPress_key8 | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 16/5 | FondCommander_KeyMask_St | Rear commander 4-key bit mask (byte 7 -> +0x94, decoder 0..31). onFondCommanderRC: 31 = invalid/ignored, otherwise the low nibble is a key mask: 1 -> ... | 0=Release 1=Key_mask1_action9 2=Key_mask2_actionC 4=Key_mask4_actionA 8=Key_mask8_actionB 31=Invalid_ignored | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 21/3 | FondCommander_Rotary_St | Rear commander rotary/push state (byte 8 -> +0x98, decoder 0..7, 7 = invalid). onFondCommanderRC: bit2 clear: 1 = rotate by -amount, 2 = rotate by +am... | 1=Rotate_negative 2=Rotate_positive 4=Push 7=Invalid | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 24/8 | FondCommander_RotaryAmount | Rear commander rotary step count (byte 9 -> +0x99, u8): number of steps applied with FondCommander_Rotary_St 1 (negated) or 2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 0/2 | FondCommanderRC_M2 | MOST 15.06.700 byte 2 (+0x80), decoder 0..3: not read by onFondCommanderRC / onFondCommanderRCStatus (they read +0x8C, +0x90, +0x94, +0x98, +0x99). Me... |  | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 2/2 | FondCommanderRC_M3 | MOST 15.06.700 byte 3 (+0x84), decoder 0..3: not read by onFondCommanderRC / onFondCommanderRCStatus (they read +0x8C, +0x90, +0x94, +0x98, +0x99). Me... |  | original_firmware; meaning inferred_meaning/not established |
| 0x29F | 4/2 | FondCommanderRC_M4 | MOST 15.06.700 byte 4 (+0x88), decoder 0..3: not read by onFondCommanderRC / onFondCommanderRCStatus (they read +0x8C, +0x90, +0x94, +0x98, +0x99). Me... |  | original_firmware; meaning inferred_meaning/not established |
| 0x366 | 0/12 | KombiExternalDisplay_M5 | CLOSE-FIELDS CLOSED: Outside temperature in the display unit, raw = 2*(T+40) (0.5 per bit, offset -40; the DBC factor stays 1). Builder F9BFBE: raw = RAM 02D0 (the value 0x2CA byte0 also carries) for Celsius, ((02D0*9 - 4... |  | original_firmware; meaning inferred_meaning/established (close-fields: unit switch VERIFIED-EXECUTED; scale VERIFIED-STATIC (one executed value); "outside temperature" EXTERNAL) |
| 0x366 | 24/2 | KombiExternalDisplay_M6 | CLOSE-FIELDS CLOSED: Temperature unit of KombiExternalDisplay_M5: profile flag 2CB8.7 (FCAE78, from table 2CAD + 2*key bit0); 1 selects the Fahrenheit conversion, 0 Celsius (F9BFC2, F9C037..F9C047). Executed: 0 after 0x2F... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC + VERIFIED-EXECUTED) |
| 0x381 | 0/8 | OilDipstick_M2 | MOST 05.00.22E byte 2 (u8). CVehVehicleCheckController::onOilDipstick only runs the vehicle-check refresh (FN_08676e70 or FN_08676f74, selected by an ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x381 | 8/4 | OilDipstick_M3 | MOST 05.00.22E byte 3 (decoder 0..15). Same handler as OilDipstick_M2 (refresh only). Meaning not established: checked the decompiled handler and the ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31D | 0/3 | RPAStatus_M2 | Tyre-puncture (RPA) status MOST 05.00.250 byte 2 (+0x80, 0..7): not read by CVehVehicleCheckController::onRPAStatus, which reads only +0x88 (= MOST by... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31D | 3/5 | RPAStatus_M3 | Tyre-puncture (RPA) status MOST 05.00.250 byte 3 (+0x84, 0..31): not read by onRPAStatus (reads +0x88 = byte 4 only). Meaning not established: checked... |  | original_firmware; meaning inferred_meaning/not established |
| 0x30F | 0/4 | TeleX_ServiceCall_b1 | Service-call teleservice field (MOST DF.01.C09 byte 1, 4 bit; status decoder consumes 6 bytes). Name external_reference (options round). Meaning not e... |  | original_firmware; meaning inferred_meaning/not established |
| 0x30F | 4/4 | TeleX_ServiceCall_b10 | Service-call teleservice field (MOST DF.01.C09 byte 10, 4 bit; status decoder consumes 6 bytes). Name external_reference (options round). Meaning not ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x30F | 8/4 | TeleX_ServiceCall_b2 | Service-call teleservice field (MOST DF.01.C09 byte 2, 4 bit; status decoder consumes 6 bytes). Name external_reference (options round). Meaning not e... |  | original_firmware; meaning inferred_meaning/not established |
| 0x313 | 0/4 | Teleservice_Status_b3 | Teleservice automatic service-call status (MOST DE.00.510 byte 3, 4 bit). Name external_reference (options round). Meaning not established: no request... |  | original_firmware; meaning inferred_meaning/not established |
| 0x313 | 4/4 | Teleservice_Availability | Availability of the automatic service call (MOST DE.00.600 byte 0, decoder 0..15). Name external_reference (options round). Value coding not establish... |  | original_firmware; meaning inferred_meaning/not established |
| 0x313 | 8/4 | Teleservice_Status_b4 | Teleservice automatic service-call status (MOST DE.00.510 byte 4, 4 bit). Name external_reference. Meaning not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x339 | 0/2 | Cfg339_Field_b0_2 | Byte0 bits0-1 of CF.01.310 status (gateway/gist name ExtFunc_F0, external_reference). IHKB60 9248702A (executed): value 1 sets $0173.7. Which climate ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x339 | 2/2 | Cfg339_Field_b2_2 | Byte0 bits2-3 of CF.01.310 status (gateway/gist name ExtFunc_F1, external_reference). IHKB60 9248702A (executed): value 1 sets $0173.7. Which climate ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x339 | 4/2 | Cfg339_Field_b4_2 | Byte0 bits4-5 of CF.01.310 status (gateway/gist name ExtFunc_F2, external_reference). IHKB60 9248702A (executed): value 1 sets $0173.6. Which climate ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x339 | 6/2 | Cfg339_Field_b6_2 | Byte0 bits6-7 of CF.01.310 status (gateway/gist name ExtFunc_F3, external_reference). IHKB60 9248702A (executed): value 1 sets $0173.6. Which climate ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3A3 | 0/3 | RemoteControlDoor_F2 | Remote-services request field (MOST 05.00.C80 control byte 2, 3 bit). Name external_reference (options round). Control-only: the status decoder reject... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3A3 | 3/3 | RemoteControlDoor_F3 | Remote-services request field (MOST byte 3, 3 bit). Name external_reference. Control-only; values not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 0/2 | CKM_IHKA_F2 | CKM climate configuration field 2 (byte0 bits0-1). Name external_reference (options round). Not read by IHKB60 9248702A (static). Meaning not establis... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 2/2 | CKM_IHKA_F3 | CKM climate configuration field 3 (byte0 bits2-3). Not read by IHKB60 (static). Meaning not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 8/3 | CKM_IHKA_F6 | CKM climate configuration field 6 (byte1 bits0-2). Not read by IHKB60 (static). Meaning not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 11/4 | CKM_IHKA_F7 | CKM climate configuration field 7 (byte1 bits3-6). Not read by IHKB60 (static). Meaning not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 16/2 | CKM_IHKA_F8 | CKM climate configuration field 8 (byte2 bits0-1). Not read by IHKB60 (static). Meaning not established. |  | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 4/2 | CKM_IHKA_ClimateStyle_Soft | CKM climate setting A (byte0 bits4-5; options name CKM_IHKA_F4). IHKB60 9248702A static + executed (ihka README, deepen-modules): the status 0x3DF mir... | 1=Off_inferred 2=On_inferred | original_firmware; meaning inferred_meaning/not established |
| 0x3DE | 6/2 | CKM_IHKA_ClimateStyle_Intensive | CKM climate setting B (byte0 bits6-7; options name CKM_IHKA_F5). IHKB60 9248702A static + executed (ihka README, deepen-modules): the status 0x3DF mir... | 1=Off_inferred 2=On_inferred | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 8/8 | ZBE_Effect_Params_B0 | Effect parameter byte 0 (MOST byte 3 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 16/8 | ZBE_Effect_Params_B1 | Effect parameter byte 1 (MOST byte 4 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 24/8 | ZBE_Effect_Params_B2 | Effect parameter byte 2 (MOST byte 5 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 32/8 | ZBE_Effect_Params_B3 | Effect parameter byte 3 (MOST byte 6 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 40/8 | ZBE_Effect_Params_B4 | Effect parameter byte 4 (MOST byte 7 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 48/8 | ZBE_Effect_Params_B5 | Effect parameter byte 5 (MOST byte 8 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1AA | 56/8 | ZBE_Effect_Params_B6 | Effect parameter byte 6 (MOST byte 9 of the ErgoCmd1Effect control, u8; byte 3 is signed -128..127 in the HMI builder). Meaning not established: check... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 0/8 | ErgoCmd1Slope_M0 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 8/2 | ErgoCmd1Push_M0 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 10/2 | ErgoCmd1PushButton1_M0 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 12/2 | ErgoCmd1PushButton2_M0 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 16/16 | ErgoCmd1CursorAbs_M3 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1B8 | 32/16 | ErgoCmd1CursorAbs_M5 | No transmit path found in the ZBE2 9334611A (bounded search; deepen-modules: no pretransmit, no IL request or cycle call for IL message 1, none in executed runs). The CIC decodes i... |  | original_firmware; meaning inferred_meaning/not established |
| 0x211 | 40/16 | StatusHUD_M3 | Field of HUDInterface::CStatusHUD (MOST E1.00.401.C byte 3), decoder range: u16 big-endian (MOST bytes 2..3, this byte LSB. Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21A | 0/1 | DippedBeam_M2 | Field of Vehicle::CDippedBeam (MOST 05.00.227.C byte 2), decoder range: u8 0..1 (decoder rejects >1). Meaning not established: checked gateway map (E6... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21A | 1/1 | LightStatus_M2 | Field of Vehicle::CLightStatus (MOST 05.00.720.C byte 2), decoder range: u8 0..1 (decoder rejects >1). Meaning not established: checked gateway map (E... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21A | 2/1 | LightStatus_M5 | Field of Vehicle::CLightStatus (MOST 05.00.720.C byte 5), decoder range: u8 0..1 (decoder rejects >1). Meaning not established: checked gateway map (E... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21A | 14/2 | LightStatus_M6 | Field of Vehicle::CLightStatus (MOST 05.00.720.C byte 6), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 2/2 | NightVisionStatus_M3 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 3), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 4/2 | NightVisionStatus_M4 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 4), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 6/2 | NightVisionStatus_M5 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 5), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 8/8 | NightVisionStatus_M6 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 6), decoder range: u8 0..255. Meaning not established: checked gateway map ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 16/8 | NightVisionStatus_M7 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 24/2 | NightVisionStatus_M8 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 8), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 26/2 | NightVisionStatus_M9 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 9), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: c... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 32/3 | NightVisionStatus_M10 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 10), decoder range: u8 0..7 (decoder rejects >7). Meaning not established: ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x21E | 40/8 | NightVisionStatus_M11 | Field of CameraNightVisionRueko::CNightVisionStatus (MOST E2.01.661.C byte 11), decoder range: u8 0..255. Meaning not established: checked gateway map... |  | original_firmware; meaning inferred_meaning/not established |
| 0x23A | 4/4 | IgnitionKey_M3 | Field of Vehicle::CIgnitionKey (MOST 05.00.224.C byte 3), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x23A | 22/2 | IgnitionKey_M5 | Field of Vehicle::CIgnitionKey (MOST 05.00.224.C byte 5), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2BA | 0/8 | Stopwatch_M3 | CLOSE-FIELDS CLOSED: Stopwatch hours 0..99 (RAM 0D78; lap: 0D74). KOMBI stopwatch (KOMB60 9197123S). Task FA9838 runs every 100 ms and counts RAM 0D75 tenths 0..9 -> 0D76 seconds 0..59 -> 0D77 minutes 0..59 -> 0D78 hours,... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-EXECUTED + VERIFIED-STATIC) |
| 0x2BA | 8/8 | Stopwatch_M4 | CLOSE-FIELDS CLOSED: Stopwatch minutes 0..59 (RAM 0D77; lap: 0D73). See Stopwatch_M3. |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-EXECUTED + VERIFIED-STATIC) |
| 0x2BA | 16/8 | Stopwatch_M5 | CLOSE-FIELDS CLOSED: Stopwatch seconds 0..59 (RAM 0D76; lap: 0D72). Executed 01, 02, 03, 04 one second apart. See Stopwatch_M3. |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-EXECUTED + VERIFIED-STATIC) |
| 0x2BA | 24/12 | Stopwatch_M7 | CLOSE-FIELDS CLOSED: Stopwatch milliseconds = tenths (RAM 0D75; lap: 0D71) x 100, 0..900 in steps of 100. The 1000 ms frames always carry 0; a non-zero value appears only in stop, lap and 5000 ms refresh frames (executed ... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-EXECUTED + VERIFIED-STATIC) |
| 0x2BA | 36/4 | Stopwatch_M2 | CLOSE-FIELDS CLOSED: Stopwatch state (byte4 high nibble): 0 running, 1 stopped (the frame carries the running counter 0D75..0D78), 2 = the frame carries the lap snapshot 0D71..0D74 (FA966F..FA9677). State 2 does not prove... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-EXECUTED + VERIFIED-STATIC) |
| 0x2C0 | 0/8 | LCDLuminance_M2 | CLOSE-FIELDS PARTLY: Producer: byte0 = RAM 0E3A (FF sent as FE = no value), byte1 = 0E3B, byte2 = 0E80/0E81; builder FAB95C (direct CanTransmit handle 13), called from FAAEF4 and the 10 ms task FAB9F6 (executed: 1235 inte... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2C0 | 8/8 | LCDLuminance_M3 | CLOSE-FIELDS PARTLY: Producer: RAM 0E3B converted from sign-magnitude (bit7 = sign) to a two-complement byte (FAAED0..FAAED9, FAB73F..FAB750), i.e. a signed value; the DBC keeps it unsigned. WHEN: see LCDLuminance_M2. Phy... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2DD | 0/2 | TuneControl_M0 | Field of ManMachineInterface::CTuneControl (MOST 10.01.512.0 byte 0), decoder range: Set/Control-only property: original status decoder rejects O. Mea... |  | original_firmware; meaning inferred_meaning/not established |
| 0x2F8 | 32/4 | ShowTimeDate_M7 | CLOSE-FIELDS CLOSED: Constant 0xF: FA94B2 ORs 0x0F into byte4 on every build (the month is the high nibble); no other writer of these bits. Executed: byte4 BF and FF only. |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC + VERIFIED-EXECUTED) |
| 0x2F8 | 56/4 | ShowTimeDate_M2 | CLOSE-FIELDS CLOSED: Clock validity code, byte7 low nibble. KOMBI builder FA94B2: 0xD when hour, minute and second (RAM 2B77..2B79) are all valid, 0xC when any is FF (bytes0-2 are then FD). The high nibble is kept (F in e... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC + VERIFIED-EXECUTED) |
| 0x31C | 16/8 | RDCValues_M2 | Field of Vehicle::CRDCValues (MOST 05.00.207.C byte 2), decoder range: u8 0..255. Meaning not established: checked gateway map (E60_MAPPINGS.csv), exe... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 24/8 | RDCValues_M3 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 32/8 | RDCValues_M4 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 40/8 | RDCValues_M5 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x31C | 48/8 | RDCValues_M6 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x32D | 0/2 | HDCStatus_M2 | Field of Vehicle::CHDCStatus (MOST 05.00.261.C byte 2), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x32D | 16/2 | HDCStatus_M3 | Field of Vehicle::CHDCStatus (MOST 05.00.261.C byte 3), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x330 | 50/2 | RangeTankStatus_M2 | CLOSE-FIELDS CLOSED: Check-control 166 flag. FD1ED2 raises CC 166 (CALLP FA8766 with 0xA6) after a debounce counter (1692 vs threshold) and sets byte6 bits2-3 = 1 (FD21E9: byte6 AND F3, OR 04); withdrawing CC 166 (FA87D4 ... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC; CC text EXTERNAL) |
| 0x367 | 0/4 | BOSExternalDisplay_M2 | CLOSE-FIELDS PARTLY: Number of CBS entries in the list (2A1B, 0..14). KOMBI CBS list frame (KOMB60 F9DAE5, called every 50 ms, executed 247 intervals of 50). One frame per entry of the CBS ID list RAM 05DC..05E9 (14 entri... |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC; task period VERIFIED-EXECUTED) |
| 0x367 | 4/4 | BOSExternalDisplay_M3 | CLOSE-FIELDS PARTLY: Number of this entry, 1..BOSExternalDisplay_M2 (2A1A + 1). See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/established (close-fields: VERIFIED-STATIC; task period VERIFIED-EXECUTED) |
| 0x367 | 8/16 | BOSExternalDisplay_M5 | CLOSE-FIELDS PARTLY: CBS item identifier: byte1 = ID byte from the list 05DC+entry, byte2 = 00 (high byte of a zero-extended byte). Which ID is which service item is not anchored. See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 24/8 | BOSExternalDisplay_M6 | CLOSE-FIELDS PARTLY: Signed 7-bit value = entry byte +9 bits0-6 sign-extended, sent when entry byte +7 bits2-3 is 1 or 3; else 0x80 = not available. See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 32/8 | BOSExternalDisplay_M7 | CLOSE-FIELDS PARTLY: Entry byte +2 (one of three parts that CALL 10C1 splits the due-day word into: byte, nibble, 5 bits; a due date reading is INFERRED), sent when entry byte +7 bits2-3 is 2 or 3; else FF. See BOSExterna... |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 40/4 | BOSExternalDisplay_M8 | CLOSE-FIELDS PARTLY: Entry byte +10 low nibble (second 10C1 part), sent when entry byte +7 bits2-3 is 2 or 3; else F. See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 44/4 | BOSExternalDisplay_M9 | CLOSE-FIELDS PARTLY: 4 + entry byte +8 bits5-6 (values 4..7), sent when entry byte +7 bits2-3 is 1 or 3; else F. See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 48/4 | BOSExternalDisplay_M10 | CLOSE-FIELDS PARTLY: Entry byte +7 bits4-5 (0..3); with value 2 and type 3 the entry byte +10 bits4-5 can blank M7/M8 (1) or M6/M9 (2). See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x367 | 52/2 | BOSExternalDisplay_M11 | CLOSE-FIELDS PARTLY: 1 + entry byte +9 bit7 (values 1..2; bit7 is set from flag 04A2.1 or cleared by mode in FA07DD). See BOSExternalDisplay_M2. |  | original_firmware; meaning inferred_meaning/not established |
| 0x388 | 40/8 | TypeCountry_M0 | CLOSE-FIELDS PARTLY: CAS3 9395657C producer: byte5 = RAM 1A5A. The 7 bytes are copied from the block 1A59..1A63 in reverse order (byte0 = 1A63, byte1 = 1A62, byte2 = 1A61, byte3 = 1A60, byte4 = 1A5B, byte5 = 1A5A, byte6 =... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 8/2 | M_Drive_M2 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 2), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60_M... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 10/3 | M_Drive_M3 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 3), decoder range: u8 0..7 (decoder rejects >7). Meaning not established: checked gateway map (E60_M... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 13/3 | M_Drive_M4 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 4), decoder range: u8 0..7 (decoder rejects >7). Meaning not established: checked gateway map (E60_M... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 20/4 | M_Drive_M6 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 6), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 24/4 | M_Drive_M7 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 7), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 28/4 | M_Drive_M8 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 8), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 32/4 | M_Drive_M9 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 9), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 38/2 | M_Drive_M0 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 0), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60_M... |  | original_firmware; meaning inferred_meaning/not established |
| 0x399 | 43/4 | M_Drive_M11 | Field of Vehicle::CM_Drive (MOST 05.00.C70.C byte 11), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway map (E6... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3A0 | 4/4 | StatusVehicleFZM_M0 | Field of Vehicle::CStatusVehicleFZM (MOST 05.00.910.C byte 0), decoder range: u8 0..15 (decoder rejects >15). Meaning not established: checked gateway... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3B3 | 16/16 | PowerConsumer_M1 | Field of Vehicle::CPowerConsumer (MOST 05.00.C0A.C byte 1), decoder range: u16 big-endian (MOST bytes 0..1, this byte LSB. Meaning not established: ch... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3B3 | 40/2 | PM_RequestParkConsumer | Field of Vehicle::CRequestParkConsumer (MOST 05.00.801.C byte 0), u8 0..3. Decoded later on the IHKA side (final audit park-ckm, chapter 2 and DBC): 1 sets $016F.0, 0/2 clear, 3 keeps; meaning on the CIC side not established. |  | VERIFIED-EXECUTED (IHKB60) |
| 0x3B3 | 42/2 | PM_ControlParkConsumer | Field of Vehicle::CControlParkConsumer (MOST 05.00.800.C byte 0), u8 0..3. Decoded later on the IHKA side (final audit park-ckm, chapter 2 and DBC): 2 stops a running park ventilation/heating within one 100 ms pass and refuses new starts, 0/1 release, 3 keeps. |  | VERIFIED-EXECUTED (IHKB60) |
| 0x3BE | 0/12 | PowerFollowUpTime_M1 | Field of Vehicle::CPowerFollowUpTime (MOST 05.00.900.C byte 1), decoder range: u16 big-endian (MOST bytes 0..1, this byte LSB. Meaning not established... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3D0 | 0/2 | ConfigTLC_M0 | Field of Vehicle::CConfigTLC (MOST 05.00.C65.C byte 0), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x3D0 | 2/2 | ConfigTLC_M1 | Field of Vehicle::CConfigTLC (MOST 05.00.C65.C byte 1), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway map (E60... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5BD | 8/8 | ServiceInquiry_M4 | Field of Services::CServiceInquiry (MOST C9.00.201.C byte 4), decoder range: u16 big-endian (MOST bytes 4..5, this byte MSB. Meaning not established: ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5BD | 16/8 | ServiceInquiry_M5 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5C0 | 8/8 | ServiceInquiry_M4 | Field of Services::CServiceInquiry (MOST C9.00.201.C byte 4), decoder range: u16 big-endian (MOST bytes 4..5, this byte MSB. Meaning not established: ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5C0 | 16/8 | ServiceInquiry_M5 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5ED | 8/8 | ServiceInquiry_M4 | Field of Services::CServiceInquiry (MOST C9.00.201.C byte 4), decoder range: u16 big-endian (MOST bytes 4..5, this byte MSB. Meaning not established: ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5ED | 16/8 | ServiceInquiry_M5 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5EE | 8/8 | ServiceInquiry_M4 | Field of Services::CServiceInquiry (MOST C9.00.201.C byte 4), decoder range: u16 big-endian (MOST bytes 4..5, this byte MSB. Meaning not established: ... |  | original_firmware; meaning inferred_meaning/not established |
| 0x5EE | 16/8 | ServiceInquiry_M5 | Field of unmapped property (MOST  byte ), decoder range: range not listed. Meaning not established: checked gateway map (E60_MAPPINGS.csv), executed H... |  | original_firmware; meaning inferred_meaning/not established |
| 0x0C4 | 16/2 | SteeringWheelAngle_M4 | Field of Vehicle::CSteeringWheelAngle (MOST 05.00.505.C byte 4), decoder range: u8 0..3 (decoder rejects >3). Meaning not established: checked gateway... |  | original_firmware; meaning inferred_meaning/not established |
| 0x1C6 | 0/8 | PDC_Tone_RearLeft | Decoded later (final audit pdc-cc-gong, chapter 17e and DBC): tone code of the rear-left group, 0 silent, 0x01..0x51 interval tone (higher = nearer), 0x52 continuous, 0x53 special code. |  | VERIFIED-EXECUTED (PDC2) + INFERRED (CIC-side byte binding) |
| 0x1C6 | 8/8 | PDC_Tone_RearRight | Decoded later (final audit pdc-cc-gong, chapter 17e and DBC): tone code of the rear-right group, 0 silent, 0x01..0x51 interval tone (higher = nearer), 0x52 continuous, 0x53 special code. |  | VERIFIED-EXECUTED (PDC2) + INFERRED (CIC-side byte binding) |
| 0x1C6 | 16/8 | PDC_Tone_FrontLeft | Decoded later (final audit pdc-cc-gong, chapter 17e and DBC): tone code of the front-left group, 0 silent, 0x01..0x51 interval tone (higher = nearer), 0x52 continuous, 0x53 special code. |  | VERIFIED-EXECUTED (PDC2) + INFERRED (CIC-side byte binding) |
| 0x1C6 | 24/8 | PDC_Tone_FrontRight | Decoded later (final audit pdc-cc-gong, chapter 17e and DBC): tone code of the front-right group, 0 silent, 0x01..0x51 interval tone (higher = nearer), 0x52 continuous, 0x53 special code. |  | VERIFIED-EXECUTED (PDC2) + INFERRED (CIC-side byte binding) |

## 17d. RX: who sends each received frame (sender-modules round, 2026-11-27)

Source: original E60 module programs from ISTA-P SP-Daten (read-only copies in `Firmware Library/<Module>-E60`, SHA-256 in each COPIED.json). Sender = the ID is in that module's own CAN TX table next to its own diagnostic (0x600+a) and NM (0x480+a) IDs. Send periods at the sender are not established in this round (IL cycle tables not decoded); PT-CAN senders reach the CIC through the gateway, so the period seen on K-CAN can differ.

| ID | sender (label) | evidence summary |
|---|---|---|
| 0x0C4 | (originating module) DSC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DSC60 6769705A.0pa (TI TMS470) TX table 0x0ADBD4 index 6, DLC 7, message object 31; DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 0, DLC 7, message object 31. Absent from the TX list of all 15 SZL360 programs, which send 0x0C8/0x0C9 (all-programs.txt). |
| 0x0CE | (originating module) DSC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DSC60 6769705A.0pa (TI TMS470) TX table 0x0ADBD4 index 8, DLC 8, message object 29; DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 1, DLC 8, message object 29. |
| 0x130 | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 5, DLC 5, buffer 0x30AF. |
| 0x1A0 | (originating module) DSC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DSC60 6769705A.0pa (TI TMS470) TX table 0x0ADBD4 index 11, DLC 8, message object 27; DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 3, DLC 8, message object 27. |
| 0x1A6 | (originating module) DSC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DSC60 6769705A.0pa (TI TMS470) TX table 0x0ADBD4 index 12, DLC 8, message object 25; DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 38, DLC 8, message object 23. |
| 0x1D0 | (originating module) DME [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | MSV70 7577968A.0pa (Siemens MSV70) TX table 0x08E6A6 index 2, DLC 8; MSD80 7611397A.0pa (Siemens MSD80) TX table 0x80080E58 index 1, DLC 8. |
| 0x1D6 | (originating module) SZL [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZL360 9204505A.0pa (NEC V850 SC4 Standard-Core) TX table 0x00F094 index 8, DLC 2. SZL260 programs in ISTA-P are partial images without the CAN tables. |
| 0x1DA | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 16, DLC 2, buffer 0x30ED. |
| 0x1E7 | (originating module) SZM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZM60 9183233A.0pa (HCS12) TX table 0x0046DF index 7, DLC 2, buffer 0x0DAB. |
| 0x1E8 | (originating module) SZM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZM60 9183233A.0pa (HCS12) TX table 0x0046DF index 6, DLC 2, buffer 0x0DA9. |
| 0x1ED | (originating module) SZM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZM60 9183233A.0pa (HCS12) TX table 0x0046DF index 3, DLC 2, buffer 0x0DA3. |
| 0x1EF | (originating module) SZM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZM60 9183233A.0pa (HCS12) TX table 0x0046DF index 2, DLC 2, buffer 0x0DA1. |
| 0x1FE | (originating module) ACSM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | ACSM60 9172018A.0pa (NEC V850 SC4 Standard-Core) TX table 0x010450 index 3, DLC 3. |
| 0x200 | (originating module) DME [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | MSV70 7577968A.0pa (Siemens MSV70) TX table 0x08E6A6 index 3, DLC 8; MSD80 7611397A.0pa (Siemens MSD80) TX table 0x80080E58 index 2, DLC 8. |
| 0x202 | (originating module) LM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | LM60 9116258A.0pa (HCS12) TX table 0x005E2A index 4, DLC 2, buffer 0x0975. |
| 0x211 | (originating module) HUD [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | HUDE60 9190880A.0pa (PowerPC) TX table 0x0222B8 index 0, DLC 7. Both HUDE60 programs (9190879A, 9190880A) use DLC 7 (all-programs.txt); the gateway route and this DBC use 8. |
| 0x21A | (originating module) LM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | LM60 9116258A.0pa (HCS12) TX table 0x005E2A index 3, DLC 3, buffer 0x0972. |
| 0x21E | (originating module) NIVI [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | NIVI65 9165000A.0pa (HCS12) TX table 0x0049A8 index 2, DLC 7, buffer 0x0E88. |
| 0x22A | (originating module) SM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SM6065 6927319A.0pa (HCS12) TX table 0x004F35 index 3, DLC 3, buffer 0x1056. One program for four seat nodes: TX list 236/232/22E/22A parallel to diag 66E/66D/66A/669 (pairing by list order is INFERRED). |
| 0x232 | (originating module) SM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SM6065 6927319A.0pa (HCS12) TX table 0x004F35 index 1, DLC 3, buffer 0x1056. One program for four seat nodes: TX list 236/232/22E/22A parallel to diag 66E/66D/66A/669 (pairing by list order is INFERRED). |
| 0x237 | (originating module) ALBV [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | ALBV60 6938911A.0pa (HCS12) TX table 0x0044F5 index 1, DLC 2, buffer 0x0C2F. |
| 0x239 | (originating module) ALBV [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | ALBV60 6938911A.0pa (HCS12) TX table 0x0044F5 index 0, DLC 2, buffer 0x0C2D. |
| 0x23A | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 4, DLC 4, buffer 0x30AB. All 8 CAS3 programs in ISTA-P list 0x23A with DLC 4 (all-programs.txt); the gateway route and this DBC use 5 (the CIC gateway completes short frames from its ROM default: e60gw/README.md, executed 1-byte-frame control). |
| 0x298 | [UNRESOLVED] | not found in the TX tables of the 95 ISTA-P E60 module folders searched (one program each; anchor search diag 0x600+a next to NM 0x480+a in IDR/BE16/LE16 and, for non-HCS12 candidates, ID<<2/ID<<18 encodings; list in sender-modules/searched_modules.txt). |
| 0x29F | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 13, DLC 5, buffer 0x30DE. Content [VERIFIED-EXECUTED, E3:ACC6]: bytes 4..8 of the 10-byte telegram buffer $2767 (new-telegram flag $262B = 1, header 0xCD, XOR over bytes 1..9 = 0, bytes 1-3 = stored ID $1F15 and not FF FF FF, byte5 bit6 = 0, word $277A = FFFF, E0:A2F7 = 0 mocked). One event frame per telegram is INFERRED (flag $31F4 bit7; IL not traced). That this buffer is the radio remote-control receiver telegram is INFERRED (its writer was not traced). The FondCommander names come from the CIC consumer. |
| 0x2A6 | (originating module) SZL [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SZL360 9204505A.0pa (NEC V850 SC4 Standard-Core) TX table 0x00F094 index 4, DLC 2. SZL260 programs in ISTA-P are partial images without the CAN tables. |
| 0x2DD | [UNRESOLVED] | not found in the TX tables of the 95 ISTA-P E60 module folders searched (one program each; anchor search diag 0x600+a next to NM 0x480+a in IDR/BE16/LE16 and, for non-HCS12 candidates, ID<<2/ID<<18 encodings; list in sender-modules/searched_modules.txt). |
| 0x2E2 | (originating module) NIVI [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | NIVI65 9165000A.0pa (HCS12) TX table 0x0049A8 index 3, DLC 3, buffer 0x0E8F. |
| 0x2E4 | (originating module) AHM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | AHM65 91671981.0pa (HCS12) TX table 0x00BC34 index 0, DLC 2, buffer 0x0272. |
| 0x2FC | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 1, DLC 7, buffer 0x3094. |
| 0x300 | [UNRESOLVED] | not found in the TX tables of the 95 ISTA-P E60 module folders searched (one program each; anchor search diag 0x600+a next to NM 0x480+a in IDR/BE16/LE16 and, for non-HCS12 candidates, ID<<2/ID<<18 encodings; list in sender-modules/searched_modules.txt). |
| 0x304 | [UNRESOLVED] | not found in the TX tables of the 95 ISTA-P E60 module folders searched (one program each; anchor search diag 0x600+a next to NM 0x480+a in IDR/BE16/LE16 and, for non-HCS12 candidates, ID<<2/ID<<18 encodings; list in sender-modules/searched_modules.txt). |
| 0x31C | (originating module) RDC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | RDC60 67852794.0pa (HCS12) TX table 0x3E811F index 0, DLC 8, buffer 0x0B9A. |
| 0x31D | (originating module) DSC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DSC60 6769705A.0pa (TI TMS470) TX table 0x0ADBD4 index 18, DLC 2, message object 23; DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 40, DLC 2, message object 23. |
| 0x326 | (originating module) EDC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | EDC65 7840414A.0pa (HCS12) TX table 0x00C397 index 3, DLC 2, buffer 0x098C. |
| 0x32D | (originating module) DSC [ID in the DXC860 table: VERIFIED-STATIC; transmit direction: INFERRED] | DXC860 6777880A.0pa (TI TMS470) TX table 0x0B01D4 index 39, DLC 3, message object 23. Not in the DSC60 6769705A table. In DXC860 the record direction byte is 3 (shared object 23, like 0x1A6/0x31D, which are direction 1 = TX in DSC60); reading 3 as TX is INFERRED. |
| 0x380 | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 12, DLC 7, buffer 0x30D7. |
| 0x381 | (originating module) DME [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | MSV70 7577968A.0pa (Siemens MSV70) TX table 0x08E6A6 index 5, DLC 2; MSD80 7611397A.0pa (Siemens MSD80) TX table 0x80080E58 index 5, DLC 2. |
| 0x388 | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 11, DLC 7, buffer 0x30D0. |
| 0x399 | (originating module) DME [INFERRED] | MSS65 7842123A.0pa (MSS6x) record table 0x02C096 index 4, DLC 6 (membership VERIFIED-STATIC). Only in the M5 engine program MSS65 (not in MSV70/MSD80). Transmit direction is INFERRED: record byte 7 is a group number, not a direction flag (group 0 holds received 0x130 next to own 0x492/0x592); 0x399 is in group 2 with 381/3B4/3B3/38E/3EF/332, which MSV70/MSD80 list as TX next to their own NM 0x492 (sender-modules/verify/V9_mss65.txt). Agrees with the external DBC (sender DME). |
| 0x3A0 | candidate [INFERRED] | 0x3A0 is in the ID<<2 list of KGM60 9113704A (header K_F3 E65, Standard-Core) next to its own diag 0x600 / NM 0x480 (the same list holds 0x232 and 0x22A, so the KGM also forwards seat frames); DLC table not decoded. Not found in any other module TX table searched. |
| 0x3B0 | (originating module) LM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | LM60 9116258A.0pa (HCS12) TX table 0x005E2A index 2, DLC 2, buffer 0x0970. |
| 0x3B3 | (originating module) DME [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | MSV70 7577968A.0pa (Siemens MSV70) TX table 0x08E6A6 index 7, DLC 6; MSD80 7611397A.0pa (Siemens MSD80) TX table 0x80080E58 index 7, DLC 6. MSV70 7577968A, MSD80 7611397A and MSS65 7842123A use DLC 6; the gateway route and this DBC use 7. |
| 0x3BE | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 0, DLC 2, buffer 0x3092. |
| 0x3D0 | (originating module) TLC [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | TLC60 9181112A.0pa (NEC V850 SC4 Standard-Core) TX table 0x020686 index 6, DLC 2. |
| 0x3D5 | (originating module) CAS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | CAS3 9395657C.0pa (S12X) TX table 0x00468C index 9, DLC 2, buffer 0x30C9. |
| 0x3D7 | (originating module) DWA [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | DWA360 9149674A.0pa (HCS12) TX table 0x005286 index 2, DLC 3, buffer 0x052D. |
| 0x3D9 | (originating module) RLS [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | RLS260 9120310A.0pa (HCS12) TX table 0x006AE2 index 4, DLC 2, buffer 0x0693. |
| 0x3DB | (originating module) SM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | SM6065 6927319A.0pa (HCS12) TX table 0x004F35 index 12, DLC 2, buffer 0x1081. |
| 0x3DD | (originating module) LM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | LM60 9116258A.0pa (HCS12) TX table 0x005E2A index 9, DLC 3, buffer 0x098B. |
| 0x3E1 | (originating module) LM60/ALC60 [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | LM60 9116258A.0pa (HCS12) TX table 0x005E2A index 8, DLC 2, buffer 0x0989; ALC60 6934837A.0pa (HCS12) TX table 0x00545E index 4, DLC 2, buffer 0x0838. Two candidate senders (light module and adaptive-light module ALC60 6934837A); sender node left unset. |
| 0x3E3 | (originating module) HKL [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | HKL61 7188110A.0pa (HCS12) TX table 0x004D23 index 2, DLC 2, buffer 0x0500. |
| 0x3F1 | [UNRESOLVED] | absent from the TX lists of all LM60 (4 decodable), LM260 (6) and LM360 (1) programs (all-programs.txt); LM60 6948578A and LM460 use other table layouts (not decoded); not found in the other searched folders. The LM attribution from the gist is unconfirmed. |
| 0x3F5 | (originating module) KBM [VERIFIED-STATIC; one program per folder unless all-programs.txt is cited] | KBM60 9176071A.0pa (HCS12) TX table 0x004078 index 8, DLC 2, buffer 0x12CB. |

Fields closed or sharpened from the sender code (CPU12 interpreter on the original code unless marked VERIFIED-STATIC):

| ID | bits | DBC name | sender-side result | label |
|---|---|---|---|---|
| 0x21E | 0/2 | NightVision_Status_St | NIVI builder: 2 when NIVI RAM $062D == 1 (39:A16E returns $062D), else 1; a second writer 38:A955..A97D (from $0EBB bits0-1) is not traced. Physical meaning per HMI: 2 adds macro key 13 | VERIFIED-EXECUTED |
| 0x21E | 2/2 | NightVisionStatus_M3 | NIVI sender: = NIVI $0DA1 bits4-5 [executed]; $0DA1 bits4-5 = 2 if bit1 of the byte that 38:A6D3 obtains through 3A:8B94 is set, else 1 (38:A706..A719) [VERIFIED-STATIC; source of that byte not traced]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 4/2 | NightVisionStatus_M4 | NIVI sender: = NIVI $0DA1 bits0-1 [executed]; = 2 if bit2 of that byte is set, else 1, and selects $0DE3 = $01A8 (2) or $01A9 (1) (38:A721..A73F) [VERIFIED-STATIC]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 6/2 | NightVisionStatus_M5 | NIVI sender: = NIVI $0DA1 bits2-3 [executed]; = 2 if bit0 of that byte is set, else 1 (38:A6EF..A703) [VERIFIED-STATIC]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 8/8 | NightVisionStatus_M6 | NIVI sender: = NIVI $0DA2 [executed]; filled at 38:A775 from a 3A:8B94 read at offset +6 [VERIFIED-STATIC]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 16/8 | NightVisionStatus_M7 | NIVI sender: = NIVI $0DE3 [executed]; = RAM $01A8 when M4 = 2, else $01A9 (38:A72D/A748, 3B:9EC8) [VERIFIED-STATIC]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 24/2 | NightVisionStatus_M8 | NIVI sender: = NIVI $0DE4 bits2-3 (init 1 at 38:B128; also set to 1 at 38:AF5A; other writers 38:AFCB/AFE4 not traced). Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 26/2 | NightVisionStatus_M9 | NIVI sender: = 2 when 3B:9D59 returns 1 and (RAM $022E >> 2) & 3 is 0 or 1, else 1 (38:B2FB..B32D; executed with 9D59 mocked; forced to 1 while counter $0471 runs). Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 32/3 | NightVisionStatus_M10 | NIVI sender: = NIVI $0DE5 bits0-2 (init 0; bit0 set at 3B:9949 when $0A06 >= 4 or $0A07 >= 4 or 3A:98B6 check, cleared at 3B:994F). Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 40/8 | NightVisionStatus_M11 | NIVI sender: = NIVI $0DA3 [executed]; filled at 38:A795 from a 3A:8B94 read at offset +0x0C [VERIFIED-STATIC]. Physical meaning not established | VERIFIED-EXECUTED |
| 0x21E | 28/2 and byte6 | (no DBC signal) | NIVI also writes bits 28-29 = $0DE4 bits4-5 (2 when $09DD != 0 at 3B:97FD, else 1) and never writes byte6 (stays 00) | VERIFIED-EXECUTED |
| 0x2E2 | 0/8 | Video_Norm | NIVI sender: = NIVI $0DE6; start-up value 09 (38:B140). Encoding of the norm/format/frequency codes not established | VERIFIED-EXECUTED |
| 0x2E2 | 8/8 | Video_Format | NIVI sender: = NIVI $0DE7 bits0-3 (bits4-7 always 0); start-up value 01 (38:B145). Encoding of the norm/format/frequency codes not established | VERIFIED-EXECUTED |
| 0x2E2 | 16/8 | Video_Frequency | NIVI sender: = NIVI $0DE5 bits3-5 (bits3-7 of the byte always 0); start-up value 02 (38:B138). Encoding of the norm/format/frequency codes not established | VERIFIED-EXECUTED |
| 0x22A | 4/4 | SeatHeating_PS_Level | SM setter 3D:BE3B writes its argument to bits4-7 [executed]; caller 3B:978A passes $1F3F when it differs from the last sent value $1275 [VERIFIED-STATIC]; the word stage comes from the DBC/CIC class name. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x22A | 8/4 | SeatClimate_PS_Level | SM setter 3D:BE52 writes bits8-11 [executed]; callers 3A:A45A/A4B0 pass $1FAB [VERIFIED-STATIC]. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x22A | 16/4 | SeatHeatingLamination_PS_Value | SM setter 3D:BE7D writes bits16-19 [executed]; caller 3D:B11E passes $0FE4 [VERIFIED-STATIC]; the IL request is skipped while $0FDC != 0 [executed]. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x22A | 0/4, 12/2, 14/2 | (no DBC signals) | SM also writes bits0-3 (3D:BE18, skipped when $0FCF == FF; caller 3A:AFB0), bits12-13 (3D:BE66, 5 callers) and bits14-15 (1 via 3D:BE9E or 3D:BD97 when $0FCF == AA, 2 via 3D:BDDC(1)) | VERIFIED-EXECUTED |
| 0x232 | 4/4 | SeatHeating_DR_Level | SM setter 3D:BE3B writes its argument to bits4-7 [executed]; caller 3B:978A passes $1F3F when it differs from the last sent value $1275 [VERIFIED-STATIC]; the word stage comes from the DBC/CIC class name. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x232 | 8/4 | SeatClimate_DR_Level | SM setter 3D:BE52 writes bits8-11 [executed]; callers 3A:A45A/A4B0 pass $1FAB [VERIFIED-STATIC]. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x232 | 16/4 | SeatHeatingLamination_DR_Value | SM setter 3D:BE7D writes bits16-19 [executed]; caller 3D:B11E passes $0FE4 [VERIFIED-STATIC]; the IL request is skipped while $0FDC != 0 [executed]. KGM60 9113704A also lists 0x232/0x22A in its ID list (gateway forwarding, INFERRED) | VERIFIED-EXECUTED |
| 0x232 | 0/4, 12/2, 14/2 | (no DBC signals) | SM also writes bits0-3 (3D:BE18, skipped when $0FCF == FF; caller 3A:AFB0), bits12-13 (3D:BE66, 5 callers) and bits14-15 (1 via 3D:BE9E or 3D:BD97 when $0FCF == AA, 2 via 3D:BDDC(1)) | VERIFIED-EXECUTED |
| 0x1E7 | 0/2 | SeatHeatingButtonDR_St | SZM: 1 when bit 0x04 of the producer argument is set, 0 when clear or while the gate $0242 bit2 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x1E7 | 2/2 | SeatClimateButtonDR_St | SZM: 1 when bit 0x02 of the producer argument is set, 0 when clear or while the gate $0242 bit2 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x1E8 | 0/2 | SeatHeatingButtonPS_St | SZM: 1 when bit 0x20 of the producer argument is set, 0 when clear or while the gate $0242 bit2 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x1E8 | 2/2 | SeatClimateButtonPS_St | SZM: 1 when bit 0x40 of the producer argument is set, 0 when clear or while the gate $0242 bit2 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x1ED | 0/2 | SeatBackWidthButtonDR_St | SZM: 1 when bit 0x01 of the producer argument is set, 0 when clear or while the gate $0BA4 == 1 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x1EF | 0/2 | SeatBackWidthButtonPS_St | SZM: 1 when bit 0x80 of the producer argument is set, 0 when clear or while the gate $0BA4 == 1 is off [executed]; that the argument is the key input and 1 = pressed is INFERRED (input scan not traced); init FC/F0 FF puts 0 here | VERIFIED-EXECUTED |
| 0x326 | 0/3 | EDCK_Status | EDC: 1 if $0771 bit5; else 3 if $0773 bit6; else 0; then overwritten with 5 if ($07F2 bit0 or bit1) and $0773 bit5, else 4 if ($07F2 bit0 or bit1) and ($03F4 bit2 or $04CE in 1..2). Mode names not established | VERIFIED-EXECUTED |
| 0x326 | 4/4 | (no DBC signal) | EDC alive counter $04B9, 0..14 then 0: +1 when the producer finds software timer $07A8 at 0 (it reloads it with 20; the timer is one of six bytes $07A8.. counted down by 39:B288 [VERIFIED-STATIC], whose call period is not established, so not "every 20 producer calls") | VERIFIED-EXECUTED |
| 0x326 | 8/8 | (no DBC signal; DLC 2 at the sender) | EDC: ((word $048B + $048D + $048F) / 3) >> 2, low 8 bits; a result FF is sent as FE; FF when $0772 bit4/5/6 is set (invalid). Physical quantity not established | VERIFIED-EXECUTED |
| 0x21A | 0/1 | DippedBeam_M2 | LM: set when $0399 bit4, or ($039F bit1 and $1032 bit6). Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 1/1 | LightStatus_M2 | LM: set when $0399 bit1, bit0 or bit2, or $0395 bit6; cleared when $0393 bit2 is set and $108B bits0-1 are 0. Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 2/1 | LightStatus_M5 | LM: set when $0399 bit7, or ($039F bit0 and $1032 bit6). Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 5/1 | LightStatus_F_FOG_LIGHTS | LM: copy of $039B bit6; cleared like bit1. Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 6/1 | LightStatus_R_FOG_LIGHTS | LM: copy of $039D bit0; cleared like bit1. Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 14/2 | LightStatus_M6 | LM60 9116258A: 0 after every build (BCLR $0973,#$C0 at 39:9C1D); FF init fill (39:8867) until the first build. Physical meaning of the LM input bytes not established | VERIFIED-EXECUTED |
| 0x21A | 3,4,7,8,9,10..12,18..23 | (no DBC signals) | LM also sends b3=$039C.1 b4=$039C.2 b7=$039A.5 b8=$039D.1 b9=$039A.0, b10-12 from $03F1/$03F2 < 0x3F, $1050 bit4 and $038D bit5, b16-17 = 0, b18-19 = 2 if $039E bit5 else 1, b20-23 alive counter $00E8 (0..14, +1 each 499 calls) | VERIFIED-EXECUTED |
| 0x29F | 0/2 | FondCommanderRC_M2 | CAS copies byte 0 of the accepted telegram buffer $2767 (telegram byte 4) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 2/2 | FondCommanderRC_M3 | CAS copies byte 0 of the accepted telegram buffer $2767 (telegram byte 4) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 4/2 | FondCommanderRC_M4 | CAS copies byte 0 of the accepted telegram buffer $2767 (telegram byte 4) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 6/2 | FondCommander_SkipSwitch_St | CAS copies byte 0 of the accepted telegram buffer $2767 (telegram byte 4) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 12/2 | FondCommander_Key8_St | CAS copies byte 1 of the accepted telegram buffer $2767 (telegram byte 5) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 16/5 | FondCommander_KeyMask_St | CAS copies byte 2 of the accepted telegram buffer $2767 (telegram byte 6) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 21/3 | FondCommander_Rotary_St | CAS copies byte 2 of the accepted telegram buffer $2767 (telegram byte 6) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x29F | 24/8 | FondCommander_RotaryAmount | CAS copies byte 3 of the accepted telegram buffer $2767 (telegram byte 7) unchanged [executed]; that the buffer is the radio remote-control telegram is INFERRED; the bit meaning is defined by the remote and the CIC consumer, not by the CAS | VERIFIED-EXECUTED |
| 0x2E4 | 0/2 | Trailer_Status | AHM (static read, 3E:7C07..7C3F): bits0-1 set to 1 when trailer state $0482 changes to 1; cleared when it changes to 4; bits2-4 = ($043A bit0)<<1 / ($0444 bit0) when state 1. Not executed (function entry not isolated) | VERIFIED-STATIC |

## 17e. Gongs, PDC tones and the check-control receipt (final-audit pdc-cc-gong, 2026-11-27)

Sources: PDC2 9185139A original code executed (frame packers, tone encoder and input logic, with harness-supplied sensor minima and mock coding values; `PDC2_EXECUTION_PASSED`), CIC Root.elf decompile and ELF tables (`ROOT_GONG_PDC_CHECK_PASSED`), jingle tables (`JINGLE_TABLES_PASSED`). Evidence folder `evidence/claude-audit26/final-audit/pdc-cc-gong`. Labels: VERIFIED-EXECUTED, VERIFIED-STATIC, INFERRED, EXTERNAL, UNRESOLVED.

**What produces the sound.** The CIC Root process plays the check-control gongs and the PDC beeps as WAV files (VERIFIED-STATIC); the KOMBI and the PDC send the requests. Whether any other unit sounds them when the CIC is absent is not established (the PDC has an own-loudspeaker path gated by coding `$03BD.2`; the owner's coding is unknown).

**Gong request (KOMBI -> CIC, 0x205 bits 0-3).** Source: Root.elf switch in 08202B94 and kombiToJingle table (pointer 0820A68C -> 08444A10); VERIFIED-STATIC.

| value | gong |
|---|---|
| 1 | CCG (check-control gong; the expansion is INFERRED) |
| 2 | DG |
| 3 | IMG on |
| 4 | IMG off |
| 5 | ACC |
| 8 | reverse-gear jingle on; acts only when coding flags japan == 1 and rueko == 0 (rueko = rear-view camera is INFERRED) |
| 9 | reverse-gear jingle off |
| 10 | IBRAKE |
| 11 | IMDG on |
| 12 | IMDG off |
| 0 | nothing |
| 6, 7, 13, 14, 15 | not handled |

**Gong receipt (CIC -> KOMBI, 0x172).** For values 1-5 and 10-12 the CIC sends `172: FF FF FF 0F F<v>` when its jingle processor reports the result of that request (v = requested value, or 0 when the result is not 0; that result 0 means success is INFERRED). Whether this happens at the start or the end of playback was not traced. The frame is composed from the per-field gateway maps #601-607; it was not produced by one executed run. For values 8 and 9 a receipt is not established. Whether the KOMBI needs the receipt is not established (the KOMB60 reaction to a gong receipt in 0x172 byte4 low nibble 1, 2 or 4 is executed: it sends 0x205 value 0 and stops its 400 ms repetition, see the 0x172 section).
Simulator recipe (INFERRED): on 0x205 value v in {1..5, 10..12}: play a sound and send `172: FF FF FF 0F F<v>` once. Do not send a receipt for 8/9.

**PDC tones (PDC -> CIC, 0x1C6).** Bytes: 0 = rear left, 1 = rear right, 2 = front left, 3 = front right (executed on the PDC side; the CIC-side byte binding is INFERRED).
- Values: 0 = silent; 0x01..0x51 = interval tone (higher = nearer; formula `0x51 - (dmin - d_cont) * 80 / range`, VERIFIED-EXECUTED with mock thresholds); 0x52 = continuous tone (the PDC writes it only when its group minimum is exactly 0); 0x53 = special code, accepted but not played by the CIC, written by the PDC test/acknowledge routine to the two rear bytes only; all four bytes > 0x53 = request discarded.
- The CIC chooses the front pair when it is active and the rear pair is inactive or has the lower code (tie -> rear). It sets balance +11 when only the first byte of the pair is active (second byte exactly 0), -11 for the opposite case.
- The CIC issues a silent request when no playable request arrived for 4 s (from the log text; timer constant not traced).
- Only the nearer group sounds; the cut-off needs engine speed AND road speed (VERIFIED-EXECUTED on the PDC).
- Simulator recipe (INFERRED): pulsed tone, interval shorter as the code rises; the real pause/pulse times per code are UNRESOLVED.

**PDC distances (0x1C2).** Unit cm (EXTERNAL, PDC_65_2.prg result names). Bytes 0-3 = rear HL, HML, HMR, HR; bytes 4-7 = front VL, VML, VMR, VR (left to right; VERIFIED-EXECUTED packer 3D:9D5F). 0xFE = no value; the minimum reported value is 20. The per-sensor raw values come from the echo tracker, which was not executed; the packer rules (minimum 20, FE) were executed with harness-supplied raw values.

**PDC status (0x24A byte0 bits 0-1).** 1 = active (the CIC opens the PDC view), 2 = not active; byte0 starts as 0x06. Executed with mocked precondition `$039A.0` = 1: reverse gear with terminal 15 gives 24A `06` -> `05` after 22 task-4 passes (about 1.1 s if the oscillator is 8 MHz, INFERRED). A second path activates without reverse gear under mocked RAM state; which input drives it was not traced (PDC button = HYPOTHESIS).

**Check-control texts (EXTERNAL).** `final-audit/pdc-cc-gong/CC_ID_TEXTS_E8x_E9x.csv` lists check-control IDs 0..450 with texts, taken from ISTA document 200000439348604 (E8x/E9x document; use for E60 is INFERRED from two matching IDs: 149 = tyre pressure monitor failed, 195 = PDC failed). The PDC2 firmware builds `5E4: 40 C3 00 39` on a PDC fault (VERIFIED-STATIC; that this frame raises CC 195 at the KOMBI is INFERRED; 0x5E4 is not in the CIC gateway route table).

**ServiceInquiry (0x5E2 mux 1).** `01 <ID hi> <ID lo> FF FF FF FF FF` asks a module to re-send that CAN ID once. Executed on the PDC for 0x1C2, 0x1C3, 0x1C6, 0x24A and 0x5E4; the PDC answers this layout from any sender ID 0x580-0x5FF with DLC >= 3 (executed). Which CIC code sets this mux (MOST C9.00.201) was not traced; other modules' behaviour is not established.

Note: the earlier statement "the CIC requests CC texts via 0x5E2 mux 0x40/0x41" is INFERRED from the PDC's own 0x5E4 frame to mean the opposite direction: mux 0x40 more likely raises or clears a check-control at the KOMBI. Whether CIC code sets E0.00.501/503 is UNRESOLVED. The HMI check-control state machine (0x336/0x338/0x172) was not executed.

## 18. Open items (honest list)
- Receiver behaviour of the CKM/body frames is now known from module firmware for CAS3, DWA360, LM260 (executed), LM460, ALC60, HKL61, SM6065 (executed or read, park-ckm round); KBM60 and RLS260 only from tables; TLC60 (0x3D2; listed in a TLC60 CAN ID list, final review), FRM, HUD and night vision are not decoded or executed.
- No HmiMain request builder, so only value ranges: 3D2, 3D8, 3E0, 3F4, 3A3 and the eight navigation IDs. 3DE (climate style), 2A4 (requestProfileSwitch) and 2AE (Second CPTVMiniAppDevCtrl setter) have decoded producers.
- Unknown field meanings: 331 cruise, 3CA per-entry values, 35A items (which services 0x20/0x21 are; acceptance of a 0x35A frame by the KOMBI was not executed), 269/273, 1AA bytes 3..9, 2F7 fuel unit and placeholder language codes, 210 call-argument assignment of the brightness/info-mask caller, the physical meaning of most sender-side fields listed in 17d (0x21E, 0x2E2, 0x326, 0x21A, 0x29F bits).
- Periods: KOMBI and CID60 periods and triggers are established by executing the original F2MC-16LX code (milliseconds INFERRED: 1 tick = 1 ms from the CAN bit timing); the send periods of all other sender modules (17d) are not established; the IHKA frames 0x242/0x2E6/0x2EA/0x2EE/0x2F0 (and 0x2F4) are cyclic while KL15 (242, 2F0) or KL_R (2E6, 2EA, 2EE, 2F4) is on, 10000/10000/10000/10000/2000/5000 ms from IL cycle table 3E:4748 and 60 s runs, plus 3 transmissions 160 ms apart per change; 0x23B/0x23D/0x3DF are event frames (scheduler passes executed, ms INFERRED; corner-hunt/timing-table, docs/TIMING.csv).
- UNRESOLVED firmware questions: which coding option fills IHKB60 RAM bit $206E.5 (it enables 0x2EE; "cabrio" is INFERRED); the writer of the 0x242 start frame `25`; what the SH4 answers to functional diagnostic requests (the IOC local server sends nothing); whether the KOMBI needs the 0x172 gong receipt for more than ending its 0x205 repetition early (that reaction is executed, chapter 17e); pause/pulse times of the PDC tones; which CIC code sets the ServiceInquiry mux; the real EEPROM values of the IHKA park blower and run time ($1664/$1665/$11C3/$11C4) and the LIN blower transmission.
- Senders of 0x298, 0x2DD, 0x300, 0x304 and 0x3F1 were not found in the module programs; 0x3A0 and 0x3E1 only have candidates (17d).
- Not run on hardware; K-CAN needs a low-speed fault-tolerant transceiver.
