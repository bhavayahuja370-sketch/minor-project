"""Catches broken edits to content.py. Run:  python -m unittest discover -s tests"""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import content  # noqa: E402


class ContentTests(unittest.TestCase):
    def test_current_content_is_valid(self):
        content.validate()  # raises with a readable list of problems

    def test_validation_catches_common_mistakes(self):
        original = copy.deepcopy(content.TOPICS)
        try:
            content.TOPICS[0]["quiz"][0]["answer"] = "E"
            content.TOPICS[0]["quiz"][1]["options"] = ["only", "three", "options"]
            with self.assertRaises(ValueError) as error:
                content.validate()
            self.assertIn("answer must be", str(error.exception))
            self.assertIn("exactly 4 options", str(error.exception))
        finally:
            content.TOPICS[:] = original

    def test_validation_catches_bad_topic_look(self):
        original = copy.deepcopy(content.TOPICS)
        try:
            content.TOPICS[0]["look"]["colors"] = ["blue"]
            with self.assertRaises(ValueError) as error:
                content.validate()
            self.assertIn("two colours", str(error.exception))
        finally:
            content.TOPICS[:] = original


if __name__ == "__main__":
    unittest.main()
