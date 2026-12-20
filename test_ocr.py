# -*- coding: utf-8 -*-
import subprocess
import unittest
from unittest.mock import patch

import bot


class TesseractOcrTests(unittest.TestCase):
    @patch('bot.subprocess.run')
    @patch('bot.shutil.which', return_value='/usr/bin/tesseract')
    def test_reads_text_with_installed_tesseract(self, _which, run):
        run.return_value = subprocess.CompletedProcess([], 0, b'Work in Poland\n', b'')

        result = bot._read_picture_tesseract('/tmp/image.img')

        self.assertEqual(result, 'Work in Poland')
        run.assert_called_once_with(
            ['/usr/bin/tesseract', '/tmp/image.img', 'stdout', '-l', 'rus+eng', '--psm', '6'],
            capture_output=True,
            timeout=45,
        )

    @patch('bot.subprocess.run')
    @patch('bot.shutil.which', return_value=None)
    def test_returns_empty_when_tesseract_is_not_installed(self, _which, run):
        self.assertEqual(bot._read_picture_tesseract('/tmp/image.img'), '')
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
