"""Shared verification for packages and consumers."""
import unittest

suite = unittest.defaultTestLoader.discover('.')
raise SystemExit(not unittest.TextTestRunner().run(suite).wasSuccessful())
