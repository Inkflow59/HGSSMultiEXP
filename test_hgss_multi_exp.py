import unittest
from types import SimpleNamespace
from unittest.mock import patch

from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0

import hgss_multi_exp as patcher


class EggHandlingTests(unittest.TestCase):
    def patched_loop(self, shift):
        version = patcher.Version("synthetic", 12, patcher._PATCHES, shift)
        data = bytearray(0x10000)
        for change in version.patches:
            start = change.address - patcher.OVERLAY_BASE + shift
            data[start:start + len(change.old)] = change.old
            for lo, hi in change.wild:
                # Exercise a release-specific BL operand, not just the reference bytes.
                data[start + lo:start + hi] = bytes.fromhex("32f64bfa")
        overlay = SimpleNamespace(data=data, fileID=0, save=lambda **kwargs: bytes(data))
        rom = SimpleNamespace(
            files=[bytes(data)],
            loadArm9Overlays=lambda: {12: overlay},
        )
        with patch.object(patcher.ndspy.code, "saveOverlayTable", return_value=b""):
            patcher.apply_patches(rom, version)
        start = 0x2245906 - patcher.OVERLAY_BASE + shift
        return bytes(data[start:start + 16])

    def test_selects_non_eggs_and_advances_past_eggs(self):
        for shift in (0, 4, 8):
            code = self.patched_loop(shift)
            for egg, destination in ((0, 0x224593A), (1, 0x224592C)):
                with self.subTest(shift=shift, egg=egg):
                    machine = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
                    machine.mem_map(0x2240000, 0x10000)
                    machine.mem_write(0x2245906 + shift, code)
                    machine.reg_write(UC_ARM_REG_R0, egg)
                    visited = []

                    def observe(uc, address, size, user_data):
                        visited.append(address)
                        if address in (0x224592C + shift, 0x224593A + shift):
                            uc.emu_stop()
                        if address == 0x224590E + shift:
                            self.fail("Reached the obsolete held-item lookup")

                    machine.hook_add(UC_HOOK_CODE, observe)
                    machine.emu_start(0x2245907 + shift, 0x2245940 + shift, count=20)
                    self.assertEqual(
                        machine.reg_read(UC_ARM_REG_PC), destination + shift, visited
                    )


if __name__ == "__main__":
    unittest.main()
