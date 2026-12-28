import unittest

import numpy as np

from Module.cosmeticsmods.texture import RecolorDefinition, make_matching_conditions, recolor_image


class Tests(unittest.TestCase):

    def test_recolor_image(self):
        red, dark_red, green, blue = (200, 0, 0, 255), (40, 0, 0, 255), (0, 200, 0, 128), (0, 0, 200, 255)
        image = np.array([[red, dark_red], [green, blue]], dtype="uint8")
        mask = np.array([[True, False], [False, True]])

        # Hue range wraps around, and the dark pixel is out of the value range
        bright_reds = make_matching_conditions([], (330, 30), None, (50, 100))
        # The first group has a mask, any other group falls back to the hue range (which matches nothing here)
        masked = make_matching_conditions([mask], (290, 300), None, None)
        definitions = [RecolorDefinition(bright_reds, 120), RecolorDefinition(masked, 0, new_saturation=0)]

        # Red matches both definitions, only the first one counts
        np.testing.assert_array_equal(
            [[(0, 200, 0, 255), dark_red], [green, (200, 200, 200, 255)]],
            recolor_image(image, definitions, group_index=0),
        )
        np.testing.assert_array_equal(
            [[(0, 200, 0, 255), dark_red], [green, blue]],
            recolor_image(image, definitions, group_index=1),
        )


if __name__ == '__main__':
    unittest.main()
