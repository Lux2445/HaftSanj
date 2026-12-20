# -*- coding: utf-8 -*-
import os
import tempfile
import unittest
from unittest.mock import patch

import ai
import bot
import config


class LoadEnvTests(unittest.TestCase):
    def test_credentials_read_documented_environment_variables(self):
        with patch.dict(os.environ, {
            'HUSHYOR_AI_KEY': 'gemini-test-key',
            'HUSHYOR_TOKEN': 'telegram-test-token',
        }, clear=False):
            self.assertEqual(ai.key(), 'gemini-test-key')
            self.assertEqual(bot.token(), 'telegram-test-token')

    def test_reads_values_without_overriding_system_environment(self):
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', delete=False) as f:
            f.write('TEST_CONFIG_FILE="from file"\nTEST_CONFIG_SYSTEM=from-file\n')
            path = f.name
        try:
            with patch.dict(os.environ, {'TEST_CONFIG_SYSTEM': 'from environment'}, clear=False):
                os.environ.pop('TEST_CONFIG_FILE', None)
                config.load_env(path)
                self.assertEqual(os.environ['TEST_CONFIG_FILE'], 'from file')
                self.assertEqual(os.environ['TEST_CONFIG_SYSTEM'], 'from environment')
        finally:
            os.remove(path)

    def test_rejects_malformed_setting(self):
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', delete=False) as f:
            f.write('not a setting\n')
            path = f.name
        try:
            with self.assertRaisesRegex(ValueError, 'expected NAME=VALUE'):
                config.load_env(path)
        finally:
            os.remove(path)


if __name__ == '__main__':
    unittest.main()
