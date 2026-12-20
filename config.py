# -*- coding: utf-8 -*-
"""Load optional local environment settings without overriding system variables."""
import os
import re


_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')


def load_env(path=None):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
    if not os.path.isfile(path):
        return

    with open(path, encoding='utf-8-sig') as f:
        for line_number, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('export '):
                line = line[7:].lstrip()
            name, separator, value = line.partition('=')
            name = name.strip()
            if not separator or not _NAME.fullmatch(name):
                raise ValueError(f'{path}:{line_number}: expected NAME=VALUE')
            value = value.strip()
            if value.startswith(("'", '"')):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError(f'{path}:{line_number}: unmatched quote')
                value = value[1:-1]
            os.environ.setdefault(name, value)


load_env()
