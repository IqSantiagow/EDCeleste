import unittest

from edceleste.services.models.outfitting import find_outfitting_module


class FindOutfittingModuleTest(unittest.TestCase):
    def test_finds_module_in_any_letter_case(self):
        module = find_outfitting_module("Int_HyperDrive_Size3_Class5")

        self.assertIsNotNone(module)
        self.assertEqual(module.size + module.rating, "3A")

    def test_special_variant_does_not_replace_the_normal_module(self):
        # outfitting.csv has a second row with this symbol, the "mercgear"
        # "Double Screaming Fragment Cannon".
        module = find_outfitting_module("hpt_slugshot_gimbal_small")

        self.assertEqual(module.name, "Fragment Cannon")
        self.assertEqual(module.mount, "Gimballed")
        self.assertEqual(module.size + module.rating, "1E")

    def test_unknown_item_gives_none(self):
        self.assertIsNone(find_outfitting_module("paintjob_cobramkiii_black"))
