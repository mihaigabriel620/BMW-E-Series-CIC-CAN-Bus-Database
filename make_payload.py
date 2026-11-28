#!/usr/bin/env python
"""make_payload.py - build a CIC TX payload from the DBC (cantools) and print the ESP32 serial command.

  python make_payload.py <MessageName|0xID> [Signal=value ...] [--zero] [--period SLOT:MS]
  python make_payload.py --list [filter]        messages / signals with value tables (filter = substring of name or ID)
  python make_payload.py --selftest             prints MAKE_PAYLOAD_SELFTEST_PASSED checks=N

value = number (dec/0x hex) or a value-table name (e.g. ParkVentilation_Request=On).
Unspecified signals keep the ROM default (GenMsgStartValue); --zero sets them to 0 instead (the HMI's "no request" style:
untouched MOST fields are 0, which the CKM receivers read as NoRequest). Bits not covered by any signal always keep the default.
Multiplexed frames (5E2 ...): give the selector too, e.g. MUX_B0=0x11, then that mux's signals.
Known rules enforced (original_firmware, see CIC_TX_COOKBOOK.md): 1D8 bytes 0-3 <= 100 and Program in {1,2,3,5,8,16,32};
1E0 values <= 100 and Program in {16,32}; 3E2 height <= 100; 2A2 never heat=On and ventilation=On together.
Labels: the rules come from original_firmware (IHKA/HMI builders); signal names are inferred_meaning/external_reference."""
import os, re, sys
import cantools

HERE = os.path.dirname(os.path.abspath(__file__))
DBC = os.path.join(HERE, '..', 'BMW_CIC_2.0.dbc')


class PayloadError(Exception):
    pass


def load():
    return cantools.database.load_file(DBC, strict=True)


def find(db, key):
    try:
        if re.fullmatch(r'0[xX][0-9A-Fa-f]+', key) or re.fullmatch(r'[0-9A-Fa-f]{3}', key) and not any(m.name == key for m in db.messages):
            return db.get_message_by_frame_id(int(key, 16))
        return db.get_message_by_name(key)
    except KeyError:
        hits = [m for m in db.messages if key.lower() in m.name.lower()]
        if len(hits) == 1:
            return hits[0]
        raise PayloadError('unknown message %r%s' % (key, ('; candidates: ' + ', '.join(m.name for m in hits[:8])) if hits else ''))


def start_value(m):
    a = m.dbc.attributes.get('GenMsgStartValue') if m.dbc else None
    b = bytes.fromhex(a.value.replace(' ', '')) if a else b'\xff' * m.length
    return b.ljust(m.length, b'\xff')[:m.length]


def parse_val(sig, txt):
    if sig.choices:
        for k, v in sig.choices.items():
            if str(v).lower() == txt.lower():
                return k
    try:
        return int(txt, 0)
    except ValueError:
        pass
    try:
        return float(txt)
    except ValueError:
        raise PayloadError('%s: %r is neither a number nor one of %s' % (sig.name, txt, sorted(map(str, (sig.choices or {}).values())) or 'no value names'))


def rules(m, vals):
    """vals: signal name -> raw/physical value (as given by the user or the default)."""
    fid = m.frame_id
    def v(n): return vals.get(n)
    if fid == 0x1D8:
        for n in ('AirDistribution_Value0_Driver', 'AirDistribution_Value1_Driver', 'AirDistribution_Value2_Driver', 'Stratification_Driver'):
            if v(n) is not None and not 0 <= v(n) <= 100:
                raise PayloadError('1D8 %s must be 0..100 (IHKA rejects more), got %s' % (n, v(n)))
        if v('Program_Driver') is not None and v('Program_Driver') not in (1, 2, 3, 5, 8, 16, 32):
            raise PayloadError('1D8 Program_Driver must be one of 1,2,3,5,8,16,32, got %s' % v('Program_Driver'))
    if fid == 0x1E0:
        for n in ('AirDistribution_Value1_Passenger', 'AirDistribution_Value2_Passenger'):
            if v(n) is not None and not 0 <= v(n) <= 100:
                raise PayloadError('1E0 %s must be 0..100, got %s' % (n, v(n)))
        if v('Program_Passenger') is not None and v('Program_Passenger') not in (16, 32):
            raise PayloadError('1E0 Program_Passenger must be 16 or 32, got %s' % v('Program_Passenger'))
    if fid == 0x3E2 and v('CKM_Tailgate_OpeningHeight') is not None and not 0 <= v('CKM_Tailgate_OpeningHeight') <= 100:
        raise PayloadError('3E2 tailgate opening height must be 0..100 percent (101 and above are rejected by the HMI builder)')
    if fid == 0x2A2 and v('ParkHeating_Request') == 2 and v('ParkVentilation_Request') == 2:
        raise PayloadError('2A2: never set park heating and park ventilation On together (the IHKA excludes them)')


def build(db, key, assigns, zero=False):
    m = find(db, key)
    sigs = {s.name: s for s in m.signals}
    user = {}
    for a in assigns:
        if '=' not in a:
            raise PayloadError('expected Signal=value, got %r' % a)
        n, t = a.split('=', 1)
        if n not in sigs:
            raise PayloadError('%s has no signal %r (try --list %s)' % (m.name, n, m.name))
        user[n] = parse_val(sigs[n], t)
    base = bytearray(start_value(m))
    sel = [s for s in m.signals if s.is_multiplexer]
    if sel:                                           # switch the mux first so the right signal group is encoded
        base[sel[0].start // 8] = int(user.get(sel[0].name, base[sel[0].start // 8]))
    cur = m.decode(bytes(base), decode_choices=False, scaling=False)
    if zero:
        cur = {k: 0 for k in cur}
        if sel:
            cur[sel[0].name] = base[sel[0].start // 8]
    for n in user:
        if n not in cur and not sigs[n].is_multiplexer:
            raise PayloadError('signal %s is not in the selected multiplex group (set %s first)' % (n, sel[0].name if sel else '?'))
    cur.update(user)
    rules(m, cur)
    for n, x in cur.items():
        s = sigs[n]
        raw = int(x)
        lo, hi = (-(1 << (s.length - 1)), (1 << (s.length - 1)) - 1) if s.is_signed else (0, (1 << s.length) - 1)
        if not lo <= raw <= hi:
            raise PayloadError('%s=%s does not fit %d bits (%d..%d)' % (n, x, s.length, lo, hi))
    data = bytearray(m.encode(cur, scaling=False, padding=False, strict=True))
    data = bytearray(data.ljust(m.length, b'\0'))
    # bits not covered by any signal keep the ROM default
    covered = bytearray(m.length)
    for s in m.signals:
        if sel and s.multiplexer_ids and cur.get(sel[0].name) not in s.multiplexer_ids:
            continue
        for b in range(s.start, s.start + s.length):
            covered[b // 8] |= 1 << (b % 8)
    dflt = bytes([0xFF]) * m.length if m.frame_id == 0x1D8 else start_value(m)   # 1D8: documented executed example uses 83 (program 32); 1E0 keeps the ROM default 80 = executed baseline
    out = bytes((data[i] & covered[i]) | (dflt[i] & ~covered[i] & 0xFF) for i in range(m.length))
    return m, out


def serial_line(m, data, period=None):
    h = ' '.join('%02X' % b for b in data)
    if period:
        slot, ms = period
        return 'txp %d %03X %d %s' % (slot, m.frame_id, ms, h)
    return 'tx %03X %s' % (m.frame_id, h)


def show(m, data, period=None):
    t = m.dbc.attributes.get('GenMsgSendType') if m.dbc else None
    print('message : %s' % m.name)
    print('CAN ID  : 0x%03X (%d)   DLC %d   sender %s' % (m.frame_id, m.frame_id, m.length, (m.senders or ['?'])[0]))
    print('bytes   : %s' % ' '.join('%02X' % b for b in data))
    print('serial  : %s' % serial_line(m, data, period))
    print('decoded : %s' % m.decode(data, decode_choices=True))


def listing(db, filt=None):
    for m in sorted(db.messages, key=lambda x: x.frame_id):
        if filt and filt.lower() not in m.name.lower() and filt.lower().lstrip('0x') != '%03x' % m.frame_id:
            continue
        print('0x%03X %-48s DLC %d  %s' % (m.frame_id, m.name, m.length, (m.senders or ['?'])[0]))
        if filt:
            for s in m.signals:
                mx = ('' if not s.multiplexer_ids else ' [mux %s]' % ','.join('0x%X' % i for i in s.multiplexer_ids)) + (' (selector)' if s.is_multiplexer else '')
                ch = ' {%s}' % ', '.join('%s=%s' % (k, v) for k, v in sorted(s.choices.items())) if s.choices else ''
                print('       %-42s bit %2d len %2d%s%s' % (s.name, s.start, s.length, mx, ch))


def selftest():
    db = load(); n = [0]; bad = []
    def eq(args, want, zero=False, msg=''):
        n[0] += 1
        try:
            m, d = build(db, args[0], args[1:], zero)
            got = ' '.join('%02X' % b for b in d)
            if got != want:
                bad.append('%s -> %s want %s' % (args, got, want))
        except Exception as e:
            bad.append('%s raised %s' % (args, e))
    def rej(args, zero=False):
        n[0] += 1
        try:
            build(db, args[0], args[1:], zero); bad.append('%s accepted' % (args,))
        except PayloadError:
            pass
    # 2A2 recipes: the two MOST-byte fields (bits 4-5, 8-9) must be 0 to give the documented C9 FC; ROM default FF leaves them 3
    eq(['0x2A2', 'ParkVentilation_Request=2', 'ParkHeating_Request=1'], 'F9 FF')   # bits 4-5 and byte1 still ROM default FF
    eq(['0x2A2', 'ParkVentilation_Request=2', 'ParkHeating_Request=1', 'ParkFunction_MOSTbyte4=0', 'ParkFunction_Preconditioning_MOSTbyte6=0'], 'C9 FC')
    eq(['0x2A2', 'ParkVentilation_Request=Off', 'ParkHeating_Request=Off', 'ParkFunction_MOSTbyte4=0', 'ParkFunction_Preconditioning_MOSTbyte6=0'], 'C5 FC')
    eq(['0x2A2', 'ParkVentilation_Request=Off', 'ParkHeating_Request=On', 'ParkFunction_MOSTbyte4=0', 'ParkFunction_Preconditioning_MOSTbyte6=0'], 'C6 FC')
    rej(['0x2A2', 'ParkVentilation_Request=On', 'ParkHeating_Request=On'])
    eq(['0x3E2', 'CKM_Tailgate_OpeningHeight=80'], '50 FF'); eq(['3E2', 'CKM_Tailgate_OpeningHeight=100'], '64 FF')
    rej(['0x3E2', 'CKM_Tailgate_OpeningHeight=101'])
    eq(['0x3D4', 'CKM_ZV_UnlockMode=DriversDoor', 'CKM_ZV_UnlockTrigger=Key_buttons'], '42 FF', zero=True); eq(['0x3D4', 'CKM_ZV_UnlockMode=AllDoors', 'CKM_ZV_UnlockTrigger=Key_buttons'], '41 FF', zero=True)
    eq(['0x3D4', 'CKM_ZV_RelockAfter2Min=On'], '08 FF', zero=True); eq(['0x3D4', 'CKM_ZV_RelockAfter2Min=Off'], '04 FF', zero=True)
    eq(['0x3D4', 'CKM_ZV_LockAfterDriveOff=On'], '20 FF', zero=True)
    eq(['0x3F0', 'CKM_LMExt_WelcomeLight=On'], 'C8 F8', zero=True); eq(['0x3F0', 'CKM_LMExt_HighBeamAssist=On'], 'E0 F8', zero=True)
    eq(['0x1D8', 'AirDistribution_Value0_Driver=50', 'AirDistribution_Value1_Driver=50', 'AirDistribution_Value2_Driver=50', 'Stratification_Driver=50', 'Program_Driver=32'], '32 32 32 32 83 FF FF FF')
    rej(['0x1D8', 'AirDistribution_Value0_Driver=101']); rej(['0x1D8', 'Program_Driver=4']); rej(['0x1D8', 'Stratification_Driver=200'])
    rej(['0x1E0', 'Program_Passenger=8']); eq(['0x1E0', 'Program_Passenger=16'], 'FF 50 0A FF 40 FF FF FF')
    rej(['0x2A2', 'NoSuchSignal=1']); rej(['0xFFF'])
    # mux frame: Kombi park-heating timer 1 06:30 on = 11 03 00 01 06 1E FD FF (CAN id 5E2 mux 0x11)
    n[0] += 1
    m, d = build(db, '0x5E2', ['MUX_B0=0x11', 'ParkTimer_Number=1', 'ParkTimer_Hour=6', 'ParkTimer_Minute=30', 'ParkTimer_Active=1'])
    r = m.decode(d, decode_choices=False)
    if not (d[0] == 0x11 and r['ParkTimer_Hour'] == 6 and r['ParkTimer_Minute'] == 30 and r['ParkTimer_Active'] == 1 and r['ParkTimer_Number'] == 1):
        bad.append('5E2 timer %s %s' % (d.hex(), r))
    n[0] += 1
    if serial_line(db.get_message_by_frame_id(0x2A2), bytes.fromhex('C9FC')) != 'tx 2A2 C9 FC' or serial_line(db.get_message_by_frame_id(0x2A2), bytes.fromhex('C9FC'), (1, 200)) != 'txp 1 2A2 200 C9 FC':
        bad.append('serial line format')
    for b in bad:
        print('FAIL', b)
    if bad:
        print('MAKE_PAYLOAD_SELFTEST_FAILED %d of %d' % (len(bad), n[0])); return 1
    print('MAKE_PAYLOAD_SELFTEST_PASSED checks=%d' % n[0]); return 0


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__); return 0
    if argv[0] == '--selftest':
        return selftest()
    db = load()
    if argv[0] == '--list':
        listing(db, argv[1] if len(argv) > 1 else None); return 0
    zero = '--zero' in argv; period = None
    args = [a for a in argv if a != '--zero']
    if '--period' in args:
        i = args.index('--period')
        try:
            s, ms = args[i + 1].split(':'); period = (int(s), int(ms))
            assert 0 <= period[0] <= 3 and period[1] >= 10
        except Exception:
            print('error: --period SLOT:MS with SLOT 0..3 and MS >= 10'); return 2
        del args[i:i + 2]
    try:
        m, d = build(db, args[0], args[1:], zero)
    except PayloadError as e:
        print('error: %s' % e); return 2
    show(m, d, period); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
