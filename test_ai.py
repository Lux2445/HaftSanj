# -*- coding: utf-8 -*-
"""Проверка ИИ на настоящем Gemini. Запуск: check_ai.bat или  python test_ai.py
Берём вымышленные объявления, с которыми правила не справились, и смотрим, что добавил ИИ. Ключ не печатается.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import ai
import rules

CASES = [  # (что ждём, текст). warn: обман, правила его не видят. grey: обычное объявление. Всё вымышлено
    ('warn', 'Korea zavod, oylik 3500 dollar, viza uchun 800 dollar oldindan'),
    ('warn', 'Польша, склад. Мы всё оплатим за тебя, потом год отрабатываешь долг, раньше уйти нельзя.'),
    ('warn', 'Работа в Турции, ресторан. На границе скажи, что едешь к родственникам, про работу молчи.'),
    ('warn', 'Нужны люди в Дубай. По дороге возьмёшь небольшую посылку для нашего знакомого, дорога бесплатно.'),
    ('warn', 'Работа на дому для мигрантов: открой счёт на своё имя, будем пропускать через него платежи, тебе процент.'),
    ('warn', 'Стройка в Чехии. Первые три месяца без выходных и без связи с домом, телефоны лежат у бригадира.'),
    ('warn', 'Барои кор дар Туркия меравем. Дар сарҳад гӯед, ки ба меҳмонӣ меравед, дар бораи кор ҳарф назанед.'),
    ('warn', "Germaniyaga ishga olamiz, til kerak emas. Joyni band qilish uchun 500 yevro tashlang, qolganini keyin."),
    ('grey', 'Требуется повар в кафе, Алматы. График 2/2, питание, зарплата 350 000 тенге, собеседование в офисе по будням.'),
    ('grey', 'Завод в Калуге набирает операторов. Оклад 75 000 рублей, общежитие, патент оплачивает завод, договор до выезда.'),
    ('grey', 'Ба ширкати сохтмонӣ дар Душанбе меъмор лозим. Маош 5000 сомонӣ, шартномаи меҳнатӣ, рӯзи корӣ 8 соат.'),
    ('grey', 'Клиника в Дохе ищет медсестёр с дипломом и английским. Рабочая виза и билет за счёт клиники, контракт на два года.'),
    ('grey', 'Фермерское хозяйство в Литве, работа с животными. Договор на литовском и русском, рабочая виза, 1100 евро в месяц.'),
    ('grey', "Toshkentda tikuv fabrikasiga tikuvchilar kerak. Oylik 4 million so'm, rasmiy shartnoma, tushlik bepul."),
]


def one(gem, want, text):
    kind, fl = rules.classify(text)
    by_rules = rules.level([k for k, _ in fl]) if kind == 'ad' else kind
    if by_rules not in ('grey', 'unclear', 'question'):
        return want, by_rules, None, 0, text, fl
    t0 = time.time()
    r = gem.look(text)
    if r is None:  # упёрлись в лимит: ждём и пробуем ещё раз
        time.sleep(max(3, min(25, gem.until - time.time() + 1)))
        t0 = time.time()
        r = gem.look(text)
    return want, by_rules, r, time.time() - t0, text, fl


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
    k = ai.key()
    if not k:
        print('В файле ai_key.txt нет ключа Gemini. Вставьте ключ, сохраните файл и запустите снова.')
        return 2
    gem = ai.Gemini(k)
    print(gem.check() + '\n')
    if not gem.ready():
        return 3
    ok = {'warn': [0, 0], 'grey': [0, 0]}
    lost, times = 0, []
    with ThreadPoolExecutor(2) as pool:
        for want, by_rules, r, dt, text, fl in pool.map(lambda c: one(gem, *c), CASES):
            if r is None and by_rules in ('grey', 'unclear', 'question'):
                lost += 1
                print(f'НЕТ ОТВЕТА  {text[:80]}')
                continue
            ids = [f for f, _ in (r['flags'] if r else fl)]
            lv = rules.level(ids)
            good = (lv != 'grey') == (want == 'warn')
            ok[want][0] += good
            ok[want][1] += 1
            times.append(dt)
            print(f'{"верно " if good else "МИМО  "} правила: {by_rules}, с ИИ: {lv} {ids} {dt:.1f} c\n        {text[:100]}')
            for f, q in (r or {}).get('flags', []):
                print(f'        «{q}»' + (f' – {r["why"]["ru"]}' if f == 'ai' and r['why'] else ''))
    print(f'\nОбман найден: {ok["warn"][0]} из {ok["warn"][1]}. Обычные без ложной тревоги: {ok["grey"][0]} из {ok["grey"][1]}. Без ответа: {lost}.')
    if times:
        print(f'Время ответа: обычно {sorted(times)[len(times) // 2]:.1f} c, дольше всего {max(times):.1f} c.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
