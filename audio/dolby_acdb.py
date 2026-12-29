#
# SPDX-FileCopyrightText: 2026 The LineageOS Project
# SPDX-License-Identifier: Apache-2.0
#

import struct
from xml.etree import ElementTree

from extract_utils.fixups_blob import blob_fixup

HEADER_SIZE = 12
DAX_PATH = 'vendor/etc/acdbdata/dax-default.xml'

SPEAKER_SUBGRAPH = 0xB0000008
DOLBY_ENABLE = 0x10904
MISOUND_ENABLE = 0x1000A101

TUNING_PARAMS = {
    'virtual-bass-rolloff-gain': 0x10730,
    'virtual-bass-harmgains': 0x10731,
    'virtual-bass-blend-linear-gain': 0x10732,
    'virtual-bass-hybgains': 0x10733,
    'virtual-bass-mix-frequency': 0x10734,
    'virtual-bass-compressor-tuning': 0x10735,
    'regulator-sibilance-suppress-enable': 0x1074E,
    'audio-optimizer-enable': 0x10759,
    'bass-mbdrc-enable': 0x1075A,
    'bass-mbdrc-tuning': 0x1075B,
    'regulator-distortion-slope': 0x10763,
    'regulator-overdrive': 0x10764,
    'regulator-timbre-preservation': 0x10765,
    'regulator-enable': 0x108F4,
    'regulator-speaker-dist-enable': 0x108F7,
    'virtual-bass-overall-gain': 0x108FA,
    'virtual-bass-slope-gain': 0x108FB,
}

PROFILE_PARAMS = {
    'volume-leveler-enable': 0x1073C,
    'volume-leveler-amount': 0x1073D,
    'volume-leveler-in-target': 0x1073E,
    'volume-leveler-out-target': 0x1073F,
    'peak-value': 0x10750,
    'volmax-boost': 0x10757,
}


def parse_values(text):
    return [int({'true': 1, 'false': 0}.get(v, v)) for v in text.split(',')]


def read_dax_params(dax_path):
    root = ElementTree.parse(dax_path).getroot()
    tuning = root.find(".//device_id[@id='default_internal_speaker']/..")
    profile = root.find(
        ".//profile[@id='0']//endpoint_type[@id='speaker']",
    )

    def value(node, name):
        return parse_values(node.find(f'.//{name}').get('value'))

    def attrs(name, *keys):
        nodes = list(tuning.iter(name))
        return [v for k in keys for n in nodes for v in parse_values(n.get(k))]

    bands = len(attrs('band_optimizer', 'frequency'))
    sibilance = 'regulator-sibilance-suppress-amounts'
    left = value(tuning, f'{sibilance}-left')
    right = value(tuning, f'{sibilance}-right')
    virtual_bass = value(profile, 'virtual-bass-process-enable')[0]

    return {
        **{pid: value(tuning, name) for name, pid in TUNING_PARAMS.items()},
        **{pid: value(profile, name) for name, pid in PROFILE_PARAMS.items()},
        # audio optimizer bands
        0x108EC: [bands, 2]
        + attrs('band_optimizer', 'frequency', 'gain_left', 'gain_right'),
        # regulator tuning
        0x108F5: [bands]
        + attrs(
            'band_regulator',
            'frequency',
            'threshold_low',
            'threshold_high',
            'isolated_band',
        ),
        # regulator stress and sibilance suppression amounts
        0x108F6: [2] + value(tuning, 'regulator-stress-amount')[:2],
        0x1074F: [2, len(left)] + left + right,
        # virtual bass
        0x108F8: value(tuning, 'virtual-bass-mode') if virtual_bass else [0],
        0x108F9: attrs(
            'virtual-bass-src-freqs',
            'frequency_low',
            'frequency_high',
        ),
        0x108FC: attrs(
            'virtual-bass-subgains',
            'harmonic_2',
            'harmonic_3',
            'harmonic_4',
        ),
        0x108FD: attrs(
            'virtual-bass-mix-freqs',
            'frequency_low',
            'frequency_high',
        ),
        DOLBY_ENABLE: [1],
        MISOUND_ENABLE: [0],
    }


class Acdb:
    def __init__(self, data):
        self.data = bytearray(data)
        self.chunks = {}
        offset = HEADER_SIZE
        while offset < len(self.data):
            name = bytes(self.data[offset : offset + 4]).decode()
            size = self.u32(offset + 4)
            self.chunks[name] = offset + 8, size
            offset += 8 + size
        assert offset == len(self.data)

    def u32(self, offset):
        return struct.unpack_from('<I', self.data, offset)[0]

    def subgraph_cal(self, subgraph):
        # Yields (instance id, param id, offset of the value pointer)
        offset = self.chunks['CSLU'][0] + 4
        while self.u32(offset) != subgraph:
            offset += 8 + 8 * self.u32(offset + 4)
        assert self.u32(offset + 4) == 1

        lut = self.chunks['CDLU'][0] + self.u32(offset + 12)
        # Only calibration without any keys is supported
        assert (self.u32(lut), self.u32(lut + 4)) == (0, 1)
        ids = self.chunks['CDDE'][0] + self.u32(lut + 8)
        pointers = self.chunks['CDDO'][0] + self.u32(lut + 12)
        for i in range(self.u32(ids)):
            entry = ids + 4 + 8 * i
            yield self.u32(entry), self.u32(entry + 4), pointers + 4 + 4 * i

    def set_params(self, subgraph, params):
        pool, pool_size = self.chunks['POOL']
        added = bytearray()
        found = []
        for _, pid, pointer in list(self.subgraph_cal(subgraph)):
            if pid not in params:
                continue

            found.append(pid)
            values = params[pid]
            value = struct.pack(f'<I{len(values)}i', 4 * len(values), *values)
            old = pool + self.u32(pointer)
            assert self.data[old : old + 4] == value[:4], hex(pid)
            if self.data[old : old + len(value)] == value:
                continue

            # Values are shared between params, add new ones instead
            struct.pack_into('<I', self.data, pointer, pool_size + len(added))
            added += value

        assert sorted(found) == sorted(params)

        self.data[pool + pool_size : pool + pool_size] = added
        struct.pack_into('<I', self.data, pool - 4, pool_size + len(added))
        struct.pack_into('<I', self.data, 8, len(self.data) - HEADER_SIZE)


def apply_dolby_speaker_tuning(ctx, file, file_path, *args, **kwargs):
    root = file_path.removesuffix(file.dst)
    params = read_dax_params(f'{root}{DAX_PATH}')

    with open(file_path, 'rb') as f:
        acdb = Acdb(f.read())
    acdb.set_params(SPEAKER_SUBGRAPH, params)
    with open(file_path, 'wb') as f:
        f.write(acdb.data)


def dolby_speaker_tuning_fixup():
    return blob_fixup().call(apply_dolby_speaker_tuning, need_tmp_dir=False)
