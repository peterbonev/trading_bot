"""Compare all 2,580 binary64 feature values against native C11 fixtures."""
import struct
import subprocess
import sys
from calendar_corpus import WIRE_BYTES
from calendar_experts import NUMERIC, INPUT, BASE_NUMERIC, BASE_INPUT, prepare


def check(executable):
    mean = [(i % 9 - 4) * .125 for i in range(NUMERIC)]
    scale = [float(1 << (i % 4)) for i in range(NUMERIC)]
    mean[BASE_NUMERIC+2], scale[BASE_NUMERIC+2] = 0., 1.
    raw = subprocess.check_output([executable])
    size = WIRE_BYTES + INPUT * 8
    assert len(raw) == 2*size
    for i in range(2):
        chunk = raw[i*size:(i+1)*size]
        x = prepare(chunk[:WIRE_BYTES], mean, scale, [3]*6, 50000)
        assert struct.pack(f'<{INPUT}d', *x) == chunk[WIRE_BYTES:], 'native parity'
        assert x[BASE_INPUT+2] == i
        if not i:
            assert x[BASE_INPUT+3:BASE_INPUT+6] == (0.,0.,0.)
        else:
            assert x[5*55+8] == 0 and x[BASE_NUMERIC+5*55+8] == 0
    print('V2 native/Python parity: 5160 binary64 inputs PASS')


if __name__ == '__main__':
    check(sys.argv[1])
