import unittest

from rodovia.tracejado import fit_cycles


class DashTests(unittest.TestCase):
    def test_projective_fit_recovers_cycle_positions(self):
        def to_pixels(s):
            return 300 * s / (s + 2)

        runs = [(to_pixels(k), to_pixels(k + .33)) for k in range(4)]
        to_cycles, residuals = fit_cycles(runs)
        self.assertLess(max(abs(r) for r in residuals), .02)
        self.assertAlmostEqual(float(to_cycles(to_pixels(2.5)) - to_cycles(to_pixels(.5))), 2, delta=.05)


if __name__ == '__main__':
    unittest.main()
