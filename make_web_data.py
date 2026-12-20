# -*- coding: utf-8 -*-
"""Переносит правила и тексты бота на сайт: создаёт web/data.js, web/sponsors.js и сайт одним файлом HaftSanj_site.html.

Запускайте после правки rules.py, links.py, texts.py или файлов в папке web:  python make_web_data.py
Сайт берёт те же шаблоны, что и бот, поэтому править их в двух местах не нужно.
"""
import base64
import json
import os
import re

import bot
import links
import rules
import texts as X

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), 'web')
IN = r'\p{L}\p{N}_'
EDGE = rf'(?:(?<=[{IN}])(?![{IN}])|(?<![{IN}])(?=[{IN}]))'


def js(p):
    """Шаблон Python -> шаблон JavaScript (флаг u): \\w, \\W и \\b должны понимать кириллицу."""
    p = p.pattern if hasattr(p, 'pattern') else p
    out, i, cls = [], 0, False
    while i < len(p):
        c = p[i]
        if c == '\\':
            n = p[i + 1]
            i += 2
            if n == 'w':
                out.append(IN if cls else f'[{IN}]')
            elif n == 'W':
                assert not cls, p
                out.append(f'[^{IN}]')
            elif n == 'b':
                assert not cls, p
                out.append(EDGE)
            elif n in 'dsSnrt' or n in r'.*+?^${}()|[]\/' or n == '-' and cls:
                out.append('\\' + n)
            else:
                assert not n.isalnum(), (n, p)
                out.append(n)
            continue
        if c == '[' and not cls:
            cls = True
        elif c == ']' and cls:
            cls = False
        out.append(c)
        i += 1
    return ''.join(out)


def data():
    R = rules
    many = lambda a: [js(r) for r in a]
    return {
        'rx': {
            'UK': js(R.UK), 'salary': many(R._salary), 'negated': many(R._negated), 'advice': js(R.ADVICE),
            'payWords': js(R._pay_words), 'payNum': js(R._pay_num), 'amt': js(R._amt), 'payv': js(R._payv), 'for_': js(R._for),
            'when': js(R._when), 'flags': [[k, js(r)] for k, (_, r) in R.FLAGS.items()], 'easy': js(R._easy), 'noexp': js(R._noexp),
            'msg': js(R._msg), 'msgOnly': js(R._msg_only), 'contact': js(R._contact), 'seasonJob': js(R._season_job),
            'skilled': js(R._skilled), 'ukJobs': [[k, js(r)] for k, r in R.UK_JOBS], 'seasonalVisa': js(R._seasonal_visa),
            'notSeason': js(R._not_season), 'dangerNeg': js(R._danger_neg), 'danger': js(R.DANGER), 'paid': js(R.PAID), 'job': js(R.JOB),
            'hello': js(R.HELLO), 'question': js(R.QUESTION), 'mask': [[k, js(r), 'i' if r.flags & re.I else ''] for k, r in R._mask],
            'sal': js(R.fold_pattern(R.SAL)), 'per': js(R.fold_pattern(R.PER)), 'cos': js(bot.COS),
            'topic': [[k, js(r)] for k, r in bot.TOPIC], 'url': js(links.URL), 'two': js(links.TWO),
        },
        'weight': R.WEIGHT, 'order': bot.ORDER, 'lat2': R._LAT2, 'lat1': R._LAT1,
        'links': {'operators': links.OPERATORS, 'official': links.OFFICIAL, 'brands': links.BRANDS, 'chats': links.CHATS,
                  'short': links.SHORT, 'free': links.FREE, 'demoOfficial': links.DEMO_OFFICIAL,
                  'demo': {h: [d, links.to_text(p)] for h, (d, p) in links.DEMO.items()}, 'regDate': links.REG_DATE, 'regUrl': X.U_REG},
        'phone': X.PHONE, 'phoneT': X.PHONE_T, 'tg': X.TG, 'quiz': X.QUIZ, 'flags': X.FLAGS, 'ukFee': X.UK_FEE, 'cards': X.CARDS,
        'countries': X.COUNTRIES, 'sources': X.SOURCES, 'examples': X.EXAMPLES,
        'L': {k: {a: b for a, b in v.items() if not callable(b)} for k, v in X.L.items()},
    }


def single():
    """Весь сайт одним файлом: его можно открыть двойным щелчком или переслать."""
    read = lambda n: open(os.path.join(WEB, n), encoding='utf-8').read()
    page = read('index.html')
    def put(old, new):
        nonlocal page
        assert page.count(old) == 1, old
        page = page.replace(old, new)
    put('<link rel="stylesheet" href="style.css">', '<style>\n' + read('style.css') + '</style>')
    put('href="icon.svg"', 'href="data:image/svg+xml;base64,' + base64.b64encode(read('icon.svg').encode()).decode() + '"')
    for n in ('config.js', 'data.js', 'engine.js', 'app.js'):
        code = read(n)
        assert '</script' not in code.lower(), n
        put(f'<script src="{n}"></script>', '<script>\n' + code + '</script>')
    put('</body>', '<script type="text/plain" id="reg">' + read('sponsors.js').split('"')[1] + '</script>\n</body>')
    out = os.path.join(os.path.dirname(WEB), 'HaftSanj_site.html')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(page)
    print('Сайт одним файлом:', os.path.getsize(out) // 1024, 'КБ')


def main():
    os.makedirs(WEB, exist_ok=True)
    note = '// Файл создаёт hushyor_bot/make_web_data.py из правил и текстов бота. Руками не править.\n'
    with open(os.path.join(WEB, 'data.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(note + 'window.HS = ' + json.dumps(data(), ensure_ascii=False, separators=(',', ':')) + ';\n')
    with open(os.path.join(HERE, 'data', 'sponsors.tsv.gz'), 'rb') as f:
        gz = base64.b64encode(f.read()).decode()
    with open(os.path.join(WEB, 'sponsors.js'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(note + 'window.HS_REG = "' + gz + '";\n')
    print('Готово:', ', '.join(f'{n} {os.path.getsize(os.path.join(WEB, n)) // 1024} КБ' for n in ('data.js', 'sponsors.js')))
    if os.path.exists(os.path.join(WEB, 'index.html')):
        single()


if __name__ == '__main__':
    main()
