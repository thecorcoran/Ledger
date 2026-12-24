import unittest

from pipeline.export import markdown_to_html


class PhotoTest(unittest.TestCase):
    def test_photo_line_becomes_a_captioned_image(self):
        out = markdown_to_html('![A "cook"](images/a-1.jpg)\n\n![Cook](images/a-1.jpg "June 1959 & after")')
        self.assertIn('<img src="images/a-1.jpg" alt="Cook"', out)
        self.assertIn("June 1959 &amp; after</figcaption>", out)
        self.assertNotIn("![", out)


if __name__ == "__main__":
    unittest.main()
