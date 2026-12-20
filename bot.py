# -*- coding: utf-8 -*-
"""ҲафтСанҷ: Telegram-бот, который проверяет предложения о работе за границей.

Запуск: start.bat или  python bot.py
Нужен только Python 3.10+, ничего устанавливать не надо.
Ключ бота от @BotFather лежит в файле token.txt рядом с этим файлом.
Переписка никуда не записывается: состояние живёт в памяти, пока программа работает.
"""
import html
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlsplit

import ai
import links
import rules
import texts as X

HERE = os.path.dirname(os.path.abspath(__file__))
API = os.environ.get('HUSHYOR_API', 'https://api.telegram.org')
KEEP = 47 * 3600  # Telegram разрешает удалять сообщения 48 часов
esc = lambda s: html.escape(s, quote=False)


# ---------- связь с Telegram ----------
class Api:
    def __init__(self, token):
        self.token = token
        self.u = urlsplit(API)
        self.loc = threading.local()

    def _conn(self, timeout):
        c = getattr(self.loc, 'c', None)
        if c is None or self.loc.t != timeout:
            cls = http.client.HTTPSConnection if self.u.scheme == 'https' else http.client.HTTPConnection
            c = self.loc.c = cls(self.u.hostname, self.u.port, timeout=timeout)
            self.loc.t = timeout
        return c

    def _raw(self, method, path, body=None, timeout=20):
        for i in range(3):
            c = self._conn(timeout)
            try:
                c.request(method, path, body, {'Content-Type': 'application/json'} if body else {})
                r = c.getresponse()
                return r.status, r.read()
            except (OSError, http.client.HTTPException):
                c.close()
                self.loc.c = None
                if i == 2:
                    raise
                time.sleep(.4 * (i + 1))

    def __call__(self, method, timeout=20, **kw):
        body = json.dumps({k: v for k, v in kw.items() if v is not None}, ensure_ascii=False).encode()
        for _ in range(3):
            _st, data = self._raw('POST', f'/bot{self.token}/{method}', body, timeout)
            j = json.loads(data)
            if j.get('ok'):
                return j['result']
            wait = j.get('parameters', {}).get('retry_after')
            if not wait or wait > 30:
                raise ApiError(j.get('error_code', 0), j.get('description', ''))
            time.sleep(wait + .2)
        raise ApiError(429, 'retry')

    def file(self, file_id, limit=10_000_000):
        f = self('getFile', file_id=file_id)
        if f.get('file_size', 0) > limit:
            raise ApiError(413, 'big')
        st, data = self._raw('GET', f'/file/bot{self.token}/{f["file_path"]}', timeout=40)
        if st != 200:
            raise ApiError(st, 'file')
        return data


class ApiError(Exception):
    def __init__(self, code, text):
        super().__init__(f'{code} {text}')
        self.code = code


# ---------- кнопки ----------
def cb(text, data):
    return {'text': text, 'callback_data': data}


def url(text, u):
    return {'text': text, 'url': u}


def menu(lang):
    t = X.L[lang]
    return {'keyboard': [[{'text': t['m_check']}], [{'text': t['m_agency']}, {'text': t['m_learn']}],
                         [{'text': t['m_help']}, {'text': t['lang_other']}]],
            'resize_keyboard': True, 'is_persistent': True, 'input_field_placeholder': t['ph']}


def human(lang, *extra):
    t = X.L[lang]
    return {'inline_keyboard': [[cb(t['b_call'], 'call')], [url(t['b_tg'], X.TG)], *extra]}


MENU = {}
for _l in X.L:
    for _k in ('m_check', 'm_agency', 'm_learn', 'm_help', 'lang_other'):
        MENU[X.L[_l][_k]] = (_k, _l)  # надпись на кнопке говорит и о языке человека
assert len(MENU) == 10

TOPIC = [  # слова вопроса -> карточка
    ('help', rules.rx(r'полици|милици|помощ|помогите|кӯмак|ёрӣ|куда\s+обра|куда\s+жалов|ба\s+куҷо\s+муроҷ')),
    ('abroad', rules.rx(r'посольств|консул|сафорат')),
    ('bank', rules.rx(r'\bкарт[аыуе]?\b|банк|\bсмс|\bsms|\bкод|бонк|\bкорт|рамз')),
    ('law', rules.rx(r'лиценз|иҷозатнома|консультац|машварат|\bправ[аои]\b|ҳуқуқ|закон|қонун')),
    ('uk', rules.rx(r'англи|британ|\buk\b|сезонн|мавсим|\bcos\b|сертификат')),
    ('top5', rules.rx(r'признак|обман|мошен|развод|аломат|қаллоб|фиреб|плат[ие]ть|предоплат|пешпардохт')),
    ('list', rules.rx(r'договор|контракт|шартнома|документ|ҳуҷҷат|отъезд|пеш\s+аз\s+сафар|турист|сайёҳ')),
]


# ---------- язык ----------
PICK = {'inline_keyboard': [[cb('Тоҷикӣ', 'lang:tj'), cb('Русский', 'lang:ru')]]}
_tj_word = re.compile(r'(?<!\w)(?:барои|маош\w*|аст|[хҳ]аст|лозим|нест|салом|шумо\w*|корфармо\w*|шартнома\w*|мехо[хҳ]\w+|мекун\w+|меди[хҳ]\w+|дар|ва|аз|ба|бо|ман)(?!\w)')


def looks_tj(text):
    """Похоже ли на таджикский: буквы ӣ ӯ ҷ ҳ қ ғ или обычные слова без них. Узбекский (ў) сюда не относим."""
    s = text.lower()
    words = re.findall(r'[^\W\d_]+', s)
    special = sum(bool(re.search('[ӣӯҷҳқғ]', x)) for x in words)
    return 'ў' not in s and (special >= 2 or special and len(words) < 12 or len(set(_tj_word.findall(s))) >= 3)


def commands(lang, with_ai):
    t = X.L[lang]
    return [{'command': a, 'description': b} for a, b in t['cmd'] + [('ai', t['ai_cmd'])] * with_ai]


COS = rules.rx(r'\bcos\b|сертификат|спонсор')


# ---------- состояние ----------
class Chat:
    def __init__(self):
        self.lang = None
        self.mode = ''
        self.ids = deque(maxlen=400)   # номера сообщений для /delete
        self.todo = []                 # сообщения, которые ждут выбора языка
        self.quiz = []
        self.rep = []
        self.last = None               # последний результат без текста объявления
        self.hits = deque(maxlen=20)
        self.no_ai = False             # человек выключил ИИ
        self.ai_hits = deque(maxlen=20)
        self.queue = deque()
        self.busy = False
        self.seen = time.time()


class Bot:
    def __init__(self, api, helper=None):
        self.api = api
        self.ai = helper               # None: ключа Gemini нет, работаем по правилам
        self.chats = {}
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(16)

    # --- отправка ---
    def send(self, cid, text, kb=None, **kw):
        c = self.chats[cid]
        m = self.api('sendMessage', chat_id=cid, text=text[:4090], parse_mode='HTML', reply_markup=kb,
                     link_preview_options={'is_disabled': True}, **kw)
        c.ids.append((time.time(), m['message_id']))
        return m['message_id']

    def edit(self, cid, mid, text, kb=None):
        try:
            self.api('editMessageText', chat_id=cid, message_id=mid, text=text[:4090], parse_mode='HTML', reply_markup=kb,
                     link_preview_options={'is_disabled': True})
        except ApiError as e:
            if 'not modified' not in str(e):
                self.send(cid, text, kb)

    # --- очередь: сообщения одного человека идут по порядку ---
    def put(self, upd):
        m = upd.get('message') or (upd.get('callback_query') or {}).get('message')
        if not m or m['chat'].get('type') != 'private':
            return
        cid = m['chat']['id']
        with self.lock:
            c = self.chats.setdefault(cid, Chat())
            c.seen = time.time()
            if len(c.queue) > 30:
                return
            c.queue.append(upd)
            if c.busy:
                return
            c.busy = True
        self.pool.submit(self.drain, cid)

    def drain(self, cid):
        c = self.chats[cid]
        while True:
            with self.lock:
                if not c.queue:
                    c.busy = False
                    return
                upd = c.queue.popleft()
            t0 = time.time()
            try:
                what = self.on_button(cid, upd['callback_query']) if 'callback_query' in upd else self.on_message(cid, upd['message'])
                print(time.strftime('%H:%M:%S'), what or 'ok', f'{time.time() - t0:.1f} c')
            except ApiError as e:
                print(time.strftime('%H:%M:%S'), 'Telegram:', e)
            except Exception as e:  # текст сообщения в журнал не пишем
                print(time.strftime('%H:%M:%S'), 'ошибка', type(e).__name__, _where(e))
                try:
                    self.send(cid, X.L[c.lang or 'ru']['error'], human(c.lang or 'ru'))
                except Exception:
                    pass

    def sweep(self):
        """Забываем всех, кто молчит двое суток."""
        with self.lock:
            for k in [k for k, c in self.chats.items() if not c.busy and time.time() - c.seen > KEEP]:
                del self.chats[k]

    # --- язык человека ---
    def remember(self, cid, lang):
        """Выбранный язык хранит сам Telegram: это язык меню команд в чате человека.
        Поэтому он не пропадает после перезапуска бота и на другом компьютере. На диск ничего не пишем."""
        self.chats[cid].lang = lang
        try:
            self.api('setMyCommands', commands=commands(lang, bool(self.ai)), scope={'type': 'chat', 'chat_id': cid})
        except ApiError as e:
            print('  язык не сохранился в Telegram:', e)

    def recall(self, cid):
        """После перезапуска узнаём у Telegram, какой язык человек выбрал раньше."""
        c = self.chats[cid]
        if c.lang is None:
            try:
                have = [x.get('description') for x in self.api('getMyCommands', scope={'type': 'chat', 'chat_id': cid}) or []]
            except ApiError:
                have = []
            c.lang = next((lang for lang in X.L if X.L[lang]['cmd'][0][1] in have), None)
            if c.lang and len(have) != len(commands(c.lang, bool(self.ai))):
                self.remember(cid, c.lang)  # ИИ с тех пор включили или убрали
        return c.lang

    def forget_langs(self):
        """Бот запущен в двух местах: язык могли сменить там, поэтому спросим у Telegram заново."""
        with self.lock:
            for c in self.chats.values():
                if not c.busy:
                    c.lang = None

    # --- входящее сообщение ---
    def on_message(self, cid, m):
        c = self.chats[cid]
        c.ids.append((time.time(), m['message_id']))
        text = (m.get('text') or m.get('caption') or '').strip()
        cmd = text.split('@')[0].split()[0].lower() if text.startswith('/') else ''
        act, label = MENU.get(text, (None, None))
        self.recall(cid)
        if label and label != c.lang:
            self.remember(cid, label)
        if cmd in ('/start', '/lang') or cmd and c.lang is None:
            c.mode, c.todo = '', []
            self.send(cid, X.CHOOSE, PICK)
            return 'start'
        if cmd == '/help':
            return self.show_help(cid)
        if cmd == '/delete':
            return self.delete(cid)
        if cmd == '/ai' and self.ai:
            self.send(cid, *self.ai_info(c))
            return 'про ИИ'
        if act:
            return self.on_menu(cid, act)
        if c.lang is None:
            if rules.danger_kind(text):    # беда: отвечаем сразу, язык уточним потом
                c.lang = 'tj' if looks_tj(text) else 'ru'
                try:
                    return self.on_text(cid, m, text)
                finally:
                    c.lang = None
                    self.send(cid, X.CHOOSE, PICK)
            if looks_tj(text):
                self.remember(cid, 'tj')
                self.send(cid, self.hello('tj'), menu('tj'))
            else:                          # русское объявление мог прислать и таджикоязычный человек: не гадаем, а спрашиваем
                c.todo = (c.todo + [(m, text)])[-3:]
                self.send(cid, X.CHOOSE_FIRST, PICK)
                return 'выбор языка'
        return self.on_text(cid, m, text)

    def on_text(self, cid, m, text):
        c = self.chats[cid]
        shot = None
        if m.get('photo'):
            shot = m['photo'][-1]['file_id']
        elif (m.get('document') or {}).get('mime_type', '').startswith('image/'):
            shot = m['document']['file_id']
        if not shot and not text:
            self.send(cid, X.L[c.lang]['voice' if m.get('voice') or m.get('audio') or m.get('video_note') else 'shot_only'], menu(c.lang))
            return 'не текст'

        now = time.time()
        if len(c.hits) == c.hits.maxlen and now - c.hits[0] < 60:
            self.send(cid, X.L[c.lang]['slow'])
            return 'часто'
        c.hits.append(now)
        hidden, trick = hidden_links(m)
        return self.check(cid, text, shot, hidden, trick)

    def on_menu(self, cid, act):
        c = self.chats[cid]
        c.mode = ''
        t = X.L[c.lang]
        if act == 'lang_other':
            self.set_lang(cid, 'tj' if c.lang == 'ru' else 'ru')
        elif act == 'm_check':
            self.send(cid, t['check_q'], {'inline_keyboard': [[cb(s, f'ex:{i}')] for i, s in enumerate(t['ex'])]})
        elif act == 'm_agency':
            c.mode = 'agency'
            self.send(cid, t['ag_q'], {'inline_keyboard': [[cb(t['b_quiz'], 'quiz')]]})
        elif act == 'm_learn':
            self.send(cid, t['learn'], self.topics(c.lang))
        else:
            return self.show_help(cid)
        return act

    def set_lang(self, cid, lang):
        """Меняет язык и повторяет последний результат на новом языке."""
        c = self.chats[cid]
        first = c.lang is None
        self.remember(cid, lang)
        t = X.L[lang]
        if first or not c.last:
            self.send(cid, self.hello(lang) if first else t['lang_set'] + '\n' + t['menu'], menu(lang))
        else:
            self.send(cid, t['lang_set'], menu(lang))
            self.send(cid, *result(lang, c.last))
        todo, c.todo = c.todo, []
        for m, text in todo:               # проверяем то, что прислали до выбора языка
            self.on_text(cid, m, text)

    def hello(self, lang):
        return X.L[lang]['hello'] + ('\n\n' + X.L[lang]['ai_hello'] if self.ai else '')

    def ai_info(self, c):
        t, on = X.L[c.lang], not c.no_ai
        return t['ai_about'].format(t['ai_state'][on]), {'inline_keyboard': [[cb(t['b_ai'][on], 'ai:off' if on else 'ai:on')]]}

    def ask_ai(self, cid, wait, text, page=''):
        """Зовём ИИ, когда правил не хватило. Возвращает (разбор, номер сообщения «подождите»).
        Разбор: None – не звали, 'off' – звали, но не ответил."""
        c, now = self.chats[cid], time.time()
        if not self.ai or c.no_ai or len(re.findall(r'[^\W\d_]', text + page)) < 12:
            return None, wait
        if not self.ai.ready() or len(c.ai_hits) == c.ai_hits.maxlen and now - c.ai_hits[0] < 3600:
            return 'off', wait
        c.ai_hits.append(now)
        if wait:
            self.edit(cid, wait, X.L[c.lang]['ai_wait'])
        else:
            wait = self.send(cid, X.L[c.lang]['ai_wait'])
        self.api('sendChatAction', chat_id=cid, action='typing')
        return self.ai.look(text, page) or 'off', wait

    def urgent(self, cid, wait, kind):
        t = X.L[self.chats[cid].lang]
        self.say(cid, wait, t['crisis' if kind == 'danger' else 'paid'],
                 human(self.chats[cid].lang, [cb(t['b_abroad'], 'abroad')], [cb(t['b_report'], 'rep')]))
        return 'опасность' if kind == 'danger' else 'уже заплачено'

    def topics(self, lang):
        return {'inline_keyboard': [[cb(v[0], 'card:' + k)] for k, v in X.CARDS[lang].items()]}

    def show_help(self, cid, wait=None):
        lang = self.chats[cid].lang
        t = X.L[lang]
        self.say(cid, wait, t['help'], human(lang, [cb(t['b_abroad'], 'abroad')], [cb(t['b_report'], 'rep')]))
        return 'помощь'

    def delete(self, cid):
        c = self.chats[cid]
        ids = [i for ts, i in c.ids if time.time() - ts < KEEP]
        lang, queue, no_ai = c.lang or 'ru', c.queue, c.no_ai
        for i in range(0, len(ids), 100):
            try:
                self.api('deleteMessages', chat_id=cid, message_ids=ids[i:i + 100])
            except ApiError:
                pass
        c.__init__()
        c.lang, c.queue, c.busy, c.no_ai = lang, queue, True, no_ai
        self.send(cid, X.L[lang]['deleted'], menu(lang))
        return 'удаление'

    # --- проверка ---
    def check(self, cid, text, shot=None, hidden=(), trick=False, example=False):
        c = self.chats[cid]
        t = X.L[c.lang]
        wait = None
        if shot:
            wait = self.send(cid, t['reading'])
            self.api('sendChatAction', chat_id=cid, action='typing')
            seen = read_picture(self.api.file(shot))
            if len(re.sub(r'\W', '', seen)) < 8 and not text:
                self.edit(cid, wait, t['shot_bad'], human(c.lang))
                return 'картинка не прочитана'
            text = (text + '\n' + seen).strip()

        found = links.find(text)
        for u in hidden:
            if u not in found:
                found.append(u)
        words = links.URL.sub(' ', text).strip()

        if c.mode == 'agency' and not found and not shot and len(text) <= 80 and '\n' not in text and not rules.HELLO.match(rules.fold(text)):
            if not (rules.danger_kind(text) or rules.QUESTION.match(rules.fold(text))):
                return self.company(cid, text)
        c.mode = ''

        safe, masked = rules.mask(links.URL.sub('…', text))
        kind, flags = rules.classify(safe) if words else ('link', [])
        if kind in ('danger', 'paid'):
            return self.urgent(cid, wait, kind)
        a = None  # разбор от ИИ
        if not found:
            if kind == 'hello':
                self.say(cid, wait, t['menu'], None)
                return 'привет'
            if kind == 'question':
                k = next((k for k, r in TOPIC if r.search(rules.fold(text))), None)
                if k:
                    return self.card(cid, k, wait)
            if kind in ('question', 'unclear'):
                a, wait = self.ask_ai(cid, wait, safe)
                got = a if isinstance(a, dict) else {'kind': kind, 'card': None}
                if got['kind'] != 'ad':
                    return self.not_ad(cid, wait, got, kind)

        res = {'flags': list(flags), 'links': [], 'masked': masked, 'many': len(found) > 2, 'ad': bool(words),
               'cos': bool(COS.search(rules.fold(safe))), 'seen': None}
        if shot:
            res['seen'] = re.sub(r'\s+', ' ', safe)[:350]
        if trick:
            res['flags'].insert(0, ('hide', ''))
        if found:
            if wait:
                self.edit(cid, wait, t['checking'])
            else:
                wait = self.send(cid, t['checking'])
            self.api('sendChatAction', chat_id=cid, action='typing')
            for r in self.pool_links(found[:2]):
                res['links'].append(r)
                for f in r.get('flags', []):
                    if f[0] not in [x[0] for x in res['flags']]:
                        res['flags'].append(f)
            if any(not r.get('bad') and not {'chat', 'free'} & {f[0] for f in r['flags']} for r in res['links']):
                res['flags'] = [f for f in res['flags'] if f[0] != 'msg']  # сайт всё-таки указан
        page = '\n'.join(r.pop('text', '') for r in res['links'] if not r.get('demo'))
        if not example and (a or verdict(res) == 'grey'):  # правила ничего не нашли или не поняли текст
            if a is None:
                a, wait = self.ask_ai(cid, wait, safe if words else '', page)
            if isinstance(a, dict) and not found and a['kind'] in ('danger', 'paid'):
                return self.urgent(cid, wait, a['kind'])
            if isinstance(a, dict) and not found and a['card']:
                return self.card(cid, a['card'], wait, t['ai_card'])
            if isinstance(a, dict):
                have = [f[0] for f in res['flags']]
                a['flags'] = [f for f in a['flags'] if f[0] not in have]
                res['flags'] += a['flags']
            res['ai'] = a if a == 'off' or a and (a['flags'] or not have) else None
        c.last = res
        self.say(cid, wait, *result(c.lang, res))
        return 'проверка: ' + verdict(res) + ('' if not res.get('ai') else ', ИИ не ответил' if a == 'off' else ', помог ИИ')

    def pool_links(self, urls):
        out = [None] * len(urls)

        def go(i, u):
            try:
                out[i] = links.check(u)
            except links.Bad:
                out[i] = {'bad': True, 'host': u[:60]}
            except Exception as e:
                print('  ссылка:', type(e).__name__)
                out[i] = {'bad': True, 'host': u[:60]}
        th = [threading.Thread(target=go, args=x, daemon=True) for x in enumerate(urls)]
        [x.start() for x in th]
        end = time.time() + 28
        [x.join(max(.1, end - time.time())) for x in th]
        return [r or {'bad': True, 'host': urls[i][:60]} for i, r in enumerate(out)]

    def say(self, cid, mid, text, kb):
        if mid:
            self.edit(cid, mid, text, kb)
        else:
            self.send(cid, text, kb)

    def company(self, cid, name):
        c = self.chats[cid]
        t = X.L[c.lang]
        st, rows = links.company(name)
        lines = '\n'.join(f'• {esc(n)}' + (f', {esc(town)}' if town else '') + (f' – {t["ag_season"]}' if 'S' in r else '') for n, town, r in rows)
        text = {'yes': t['ag_yes'], 'like': t['ag_like'], 'no': t['ag_no']}[st].format(lines if rows else esc(name[:60]))
        self.send(cid, text + t['ag_date'].format(f'<a href="{X.U_REG}">GOV.UK</a>, {links.REG_DATE}'),
                  {'inline_keyboard': [[cb(t['b_quiz'], 'quiz')], [cb(t['b_call'], 'call')]]})
        return 'фирма: ' + st

    def not_ad(self, cid, wait, got, kind):
        """Не объявление: беда, вопрос или непонятный текст."""
        lang = self.chats[cid].lang
        t = X.L[lang]
        if got['kind'] in ('danger', 'paid'):
            return self.urgent(cid, wait, got['kind'])
        if got['card']:
            return self.card(cid, got['card'], wait, t['ai_card'])
        if 'question' in (kind, got['kind']):
            self.say(cid, wait, t['noans'], self.topics(lang))
            return 'вопрос без ответа'
        self.say(cid, wait, t['unclear'], {'inline_keyboard': [[cb(s, f'ex:{i}')] for i, s in enumerate(t['ex'])]})
        return 'непонятно'

    def card(self, cid, k, wait=None, head=''):
        lang = self.chats[cid].lang
        if k == 'help':
            return self.show_help(cid, wait)
        if k == 'abroad':
            return self.abroad(cid, wait)
        self.say(cid, wait, (head + '\n\n' if head else '') + X.CARDS[lang][k][1], human(lang))
        return 'карточка ' + k

    def abroad(self, cid, wait=None):
        lang = self.chats[cid].lang
        b = [cb(f'{x[1]} {x[2 if lang == "ru" else 3]}', 'c:' + x[0]) for x in X.COUNTRIES]
        self.say(cid, wait, X.L[lang]['abroad_q'], {'inline_keyboard': [b[i:i + 2] for i in range(0, len(b), 2)]})
        return 'страны'

    # --- кнопки под сообщениями ---
    def on_button(self, cid, q):
        c = self.chats[cid]
        mid, data = q['message']['message_id'], q.get('data', '')
        try:
            self.api('answerCallbackQuery', callback_query_id=q['id'])
        except ApiError:
            pass  # кнопку нажали давно
        if data.startswith('lang:'):
            self.set_lang(cid, 'tj' if data.endswith('tj') else 'ru')
            return 'язык'
        if not self.recall(cid):  # программа перезапускалась, а выбора в Telegram нет: смотрим на язык самого сообщения
            self.remember(cid, 'tj' if re.search('[ғӣқӯҳҷ]', json.dumps(q['message'], ensure_ascii=False).lower()) else 'ru')
        t = X.L[c.lang]
        k, _, arg = data.partition(':')
        if k == 'call':
            m = self.api('sendContact', chat_id=cid, phone_number=X.PHONE, first_name=t['call_name'])
            c.ids.append((time.time(), m['message_id']))
            self.send(cid, t['call_note'])
        elif k == 'ex' and arg in '012':
            ad = X.EXAMPLES[c.lang][int(arg)]
            self.send(cid, t['ex_note'] + '\n\n' + esc(ad))
            return 'пример, ' + self.check(cid, ad, example=True)
        elif k == 'ai' and self.ai:
            c.no_ai = arg == 'off'
            self.edit(cid, mid, *self.ai_info(c))
        elif k == 'src':
            s = X.SOURCES[c.lang]
            ids = [X.FLAGS[c.lang][f[0]][2] for f in (c.last or {}).get('flags', [])]
            keys = [x for x in ('iom', 'law', 'ukfarm', 'ukseason', 'ukjob') if x in ids] or ['iom']
            if (c.last or {}).get('links'):
                keys.append('link')
            self.send(cid, s['title'] + '\n\n' + '\n'.join('• ' + s[x] for x in keys) + '\n\n<i>' + s['note_ai' if self.ai else 'note'] + '</i>')
        elif k == 'card' and arg in X.CARDS[c.lang]:
            return self.card(cid, arg)
        elif k == 'abroad':
            return self.abroad(cid)
        elif k == 'c':
            x = next((x for x in X.COUNTRIES if x[0] == arg), None)
            if x:
                i = c.lang != 'ru'
                self.send(cid, t['abroad'].format(flag=x[1], name=x[2 + i], sos=x[4], emb=x[5 + i].replace('\n', '\n🏛 ')),
                          {'inline_keyboard': [[url(t['b_tg'], X.TG)], [cb(t['b_abroad'].split(' ')[0] + ' ' + t['b_back'].split(' ', 1)[1], 'abroad')]]})
        elif k == 'quiz':
            c.mode, c.quiz = '', []
            self.send(cid, *self.quiz_q(c))
        elif k == 'qz':  # qz:номер:ответ
            n, _, a = arg.partition(':')
            if not n.isdigit() or int(n) > len(c.quiz) or a not in ('y', 'n', 'd'):
                c.quiz = []
                self.edit(cid, mid, *self.quiz_q(c))
                return 'опрос заново'
            c.quiz = c.quiz[:int(n)] + [a]
            self.edit(cid, mid, *(self.quiz_q(c) if len(c.quiz) < 7 else self.quiz_end(c)))
        elif k == 'rep':
            n, _, a = arg.partition(':')
            if not arg:
                c.rep = []
                self.send(cid, *self.rep_q(c, t['rep_start'] + '\n\n'))
            elif n.isdigit() and a.isdigit() and int(n) <= len(c.rep) and int(n) < 4 and int(a) < len(t['rep'][int(n)][1]):
                c.rep = c.rep[:int(n)] + [int(a)]
                if len(c.rep) < 4:
                    self.edit(cid, mid, *self.rep_q(c))
                else:
                    txt = t['rep_text'].format(*(t['rep'][i][1][v] for i, v in enumerate(c.rep)))
                    self.edit(cid, mid, t['rep_done'].format(esc(txt)),
                              {'inline_keyboard': [[url(t['b_send'], X.TG)], [cb(t['b_call'], 'call')]]})
                    c.rep = []
            else:
                c.rep = []
                self.edit(cid, mid, *self.rep_q(c))
        return 'кнопка ' + k

    def quiz_q(self, c):
        t, i = X.L[c.lang], len(c.quiz)
        kb = [[cb(t['yes'], f'qz:{i}:y'), cb(t['no'], f'qz:{i}:n')], [cb(t['dk'], f'qz:{i}:d')]]
        return f'<i>{t["q_of"].format(i + 1)}</i>\n\n<b>{t["quiz"][i]}</b>', {'inline_keyboard': kb}

    def quiz_end(self, c):
        t = X.L[c.lang]
        bad = [i for i, a in enumerate(c.quiz) if a == X.QUIZ[i][0]]
        ask = [i for i, a in enumerate(c.quiz) if a == 'd']
        score = sum(X.QUIZ[i][1] for i in bad)
        strong = sum(X.QUIZ[i][1] >= 2 for i in bad)
        lv = 'red' if score >= 4 or strong >= 2 else 'orange' if score or len(ask) >= 3 else 'grey'
        out = [t['lv'][lv] + '\n' + t['do'][lv]]
        if bad:
            out.append(f'<b>{t["q_bad"]}</b>\n' + '\n'.join('• ' + t['quiz_s'][i] for i in bad))
        if ask:
            out.append(f'<b>{t["q_ask"]}</b>\n' + '\n'.join('• ' + t['quiz_ask'][i] for i in ask))
        out.append(t['after'])
        plain = ', '.join(t['quiz_s'][i] for i in bad)
        return '\n\n'.join(out), human(c.lang, [url(t['b_share'], share(c.lang, lv, plain))])

    def rep_q(self, c, head=''):
        t, i = X.L[c.lang], len(c.rep)
        q, opts = t['rep'][i]
        b = [cb(o, f'rep:{i}:{j}') for j, o in enumerate(opts)]
        w = 1 if max(map(len, opts)) > 18 else 2
        return f'{head}<i>{i + 1}/4</i>\n<b>{q}</b>', {'inline_keyboard': [b[j:j + w] for j in range(0, len(b), w)]}


# ---------- сборка ответа ----------
def verdict(res):
    ids = [f[0] for f in res['flags']]
    lv = rules.level(ids)
    if lv == 'grey' and not res['ad']:
        ok = [r for r in res['links'] if not r.get('bad') and (r['facts']['read'] or r['facts']['official'])]
        if not ok:
            return 'nodata'
        if len(ok) == len(res['links']) and all(r['facts']['official'] for r in ok):
            return 'official'
    return lv


def share(lang, lv, plain):
    t = X.L[lang]
    text = t['share'].format(t['lv_plain'][lv], plain and plain[0].upper() + plain[1:] + '.').replace('\n\n', '\n')
    return 'https://t.me/share/url?url=' + quote(X.TG, safe='') + '&text=' + quote('\n' + text, safe='')


ORDER = ['inj', 'fake', 'hide', 'pay', 'hold', 'uk_job', 'uk_season', 'doc', 'tour', 'visa', 'ctr', 'new', 'ip', 'uk_msg', 'ai', 'card', 'good',
         'msg', 'rush', 'chat', 'young', 'short', 'free', 'http']


def result(lang, res):
    """Текст ответа и кнопки."""
    t, F = X.L[lang], X.FLAGS[lang]
    lv = verdict(res)
    flags = sorted(res['flags'], key=lambda f: (-min(rules.WEIGHT[f[0]], 4), ORDER.index(f[0])))
    out = []
    if res['seen']:
        out.append(f'<i>{t["shot_text"]}</i>\n<blockquote expandable>{esc(res["seen"])}</blockquote>')
    out.append(t['lv'][lv] + '\n' + t['do'][lv])
    lt = t['link']
    for r in res['links']:
        if r.get('bad'):
            out.append(lt['title'].format(esc(r['host'])) + '\n' + lt['bad'])
            continue
        f = r['facts']
        show = r['show'].encode().decode('idna') if 'xn--' in r['show'] else r['show']
        s = [lt['title'].format(esc(show)) + (lt['demo'] if r['demo'] else '')]
        if r['via']:
            s.append(lt['via'].format(esc(r['via'])))
        if f['official']:
            s.append(lt['official'].format(esc(f['official'])))
        if f['like']:
            s.append(lt['like'].format(esc(f['like'])))
        if f['age'] is not None and not f['official']:
            s.append(lt['age'].format(t['days'](f['age'])))
        elif not (f['official'] or {'chat', 'free', 'ip', 'short'} & {x[0] for x in r['flags']}):
            s.append(lt['age_no'])
        s.append(lt['read'] if f['read'] else lt['noread'])
        out.append('\n'.join(s))
    if res['many']:
        out.append(lt['many'])
    top, rest = flags[:3], flags[3:]
    for i, (k, quote_) in enumerate(top, 1):
        head, why, _src = F[k]
        if k == 'ai' and (res['ai']['why'] or {}).get(lang):
            why = esc(res['ai']['why'][lang])
        s = f'{i}. <b>{head}</b>\n'
        if quote_ and k not in ('fake', 'chat', 'free', 'short', 'ip'):
            s += f'<i>{t["from"]}«{esc(quote_.split("|", 1)[-1])}»</i>\n'
        s += why
        if k == 'pay' and (res['cos'] or COS.search(rules.fold(quote_))):
            s += ' ' + X.UK_FEE[lang]
        out.append(s)
    if rest:
        names = [F[k][0] for k, _ in rest]
        out.append(t['more'].format('; '.join(n[0].lower() + n[1:] for n in names)))
    a = res.get('ai')
    if a:
        out.append(t['ai_off'] if a == 'off' else t['ai_found'] if a['flags'] else t['ai_none'])
        ask = [x[lang] for x in a['ask'] if x[lang]] if a != 'off' else []
        if ask:
            out.append(t['ai_ask'] + '\n' + '\n'.join('• ' + esc(x) for x in ask))
    if res['masked']:
        out.append(t['masked'].format(', '.join(t['mk'][m] for m in res['masked'])))
    out.append(t['after'])
    plain = '; '.join(F[k][0] for k, _ in flags[:4])
    return '\n\n'.join(out), human(lang, [url(t['b_share'], share(lang, lv, plain))], [cb(t['b_src'], 'src')])


def hidden_links(m):
    """Ссылки, спрятанные под словами и кнопками. Второе значение: текст показывает один адрес, а ведёт на другой."""
    text = m.get('text') or m.get('caption') or ''
    raw = text.encode('utf-16-le')
    out, trick = [], False
    for e in (m.get('entities') or []) + (m.get('caption_entities') or []):
        if e.get('type') == 'text_link':
            out.append(e['url'])
            shown = raw[e['offset'] * 2:(e['offset'] + e['length']) * 2].decode('utf-16-le', 'ignore').strip()
            if links.URL.fullmatch(shown):
                try:
                    trick |= links.base(links.split(shown)[2]) != links.base(links.split(e['url'])[2])
                except links.Bad:
                    pass
    for row in (m.get('reply_markup') or {}).get('inline_keyboard', []):
        out += [b['url'] for b in row if str(b.get('url', '')).startswith('http')]
    return [u for u in out if u.startswith('http')][:3], trick


_ocr = threading.Semaphore(2)


def read_picture(data):
    """Текст с картинки: встроенное распознавание Windows, без интернета. Файл сразу удаляется."""
    if os.name != 'nt':
        return ''
    fd, path = tempfile.mkstemp(suffix='.img')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        with _ocr:
            p = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', os.path.join(HERE, 'ocr.ps1'),
                                '-Path', path, '-Lang', 'ru,en-US'], capture_output=True, timeout=45,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        parts = dict(re.findall(r'@@([\w-]+)\r?\n(.*?)(?=@@|\Z)', p.stdout.decode('utf-8', 'replace'), re.S))
        ru, en = parts.get('ru', '').strip(), parts.get('en-US', '').strip()
        if not ru:
            return en
        cyr, lat = len(re.findall('[а-яё]', ru, re.I)), len(re.findall('[a-z]', ru, re.I))
        return en if lat > cyr * 2 and en else ru
    except (OSError, subprocess.SubprocessError):
        return ''
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _where(e):
    tb = e.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f'{os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno}' if tb else ''


# ---------- запуск ----------
def token():
    t = os.environ.get('HUSHYOR_TOKEN', '')
    p = os.path.join(HERE, 'token.txt')
    if not t and os.path.exists(p):
        with open(p, encoding='utf-8-sig') as f:
            m = re.search(r'\d{6,}:[\w-]{30,}', f.read())
            t = m.group() if m else ''
    return t


def setup(api, with_ai=False):
    """Описание и команды бота на двух языках."""
    for lang, code in (('ru', None), ('ru', 'ru'), ('tj', 'tg')):
        t = X.L[lang]
        try:
            api('setMyCommands', commands=commands(lang, with_ai), language_code=code)
            api('setMyDescription', description=t['about'], language_code=code)
            api('setMyShortDescription', short_description=t['short'], language_code=code)
        except ApiError:
            pass


def main():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='replace', line_buffering=True)
        except AttributeError:
            pass
    tk = token()
    if not tk:
        p = os.path.join(HERE, 'token.txt')
        if not os.path.exists(p):
            with open(p, 'w', encoding='utf-8') as f:
                f.write('Вставьте ключ от @BotFather на следующую строку, сохраните и закройте этот файл:\n\n')
        if os.name == 'nt' and sys.stdin and sys.stdin.isatty():
            print('Открываю token.txt. Вставьте ключ от @BotFather, сохраните файл и закройте Блокнот.')
            subprocess.run(['notepad', p])
            tk = token()
        if not tk:
            print('Нет ключа бота. Вставьте ключ от @BotFather в файл token.txt и запустите снова.')
            return 2
    api = Api(tk)
    try:
        me = api('getMe')
        api('deleteWebhook')
    except ApiError as e:
        print('Telegram не принял ключ. Проверьте token.txt.' if e.code in (401, 404) else f'Ошибка Telegram: {e}')
        return 2
    except OSError:
        print('Нет связи с Telegram. Проверьте интернет и запустите снова.')
        return 3
    k = ai.key()
    helper = ai.Gemini(k) if k else None
    setup(api, bool(helper))
    if helper:
        threading.Thread(target=lambda: print(helper.check()), daemon=True).start()
    else:
        print('ИИ выключен: в файле ai_key.txt нет ключа Gemini. Бот работает по правилам.')
    threading.Thread(target=links.company, args=('warm up',), daemon=True).start()
    bot = Bot(api, helper)
    print(f'Бот работает: https://t.me/{me["username"]}\nНе закрывайте это окно. Остановить: Ctrl+C\n')
    off, pause, swept = None, 1, time.time()
    while True:
        try:
            for u in poll(api, off):
                off = u['update_id'] + 1
                bot.put(u)
            pause = 1
        except KeyboardInterrupt:
            print('Бот остановлен.')
            return 0
        except ApiError as e:
            if e.code == 409:
                print('Этот бот уже запущен в другом окне или на другом компьютере. Закройте лишний.')
                bot.forget_langs()
            elif e.code == 401:
                print('Ключ больше не действует. Возьмите новый у @BotFather.')
                return 2
            else:
                print('Telegram:', e)
            time.sleep(5)
        except (OSError, http.client.HTTPException, ValueError):
            print(time.strftime('%H:%M:%S'), 'нет связи, пробую снова…')
            time.sleep(pause)
            pause = min(pause * 2, 20)
        if time.time() - swept > 3600:
            bot.sweep()
            swept = time.time()


def poll(api, off):
    body = {'timeout': 50, 'allowed_updates': ['message', 'callback_query']}
    if off:
        body['offset'] = off
    st, data = api._raw('POST', f'/bot{api.token}/getUpdates', json.dumps(body).encode(), 65)
    j = json.loads(data)
    if not j.get('ok'):
        raise ApiError(j.get('error_code', st), j.get('description', ''))
    return j['result']


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('Бот остановлен.')
