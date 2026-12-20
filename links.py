# -*- coding: utf-8 -*-
"""Проверка ссылки: адрес, возраст сайта, официальный список, текст страницы.

Страница открывается на компьютере бота, а не в телефоне человека.
Внутренние адреса сети закрыты, размер и время ответа ограничены.
"""
import datetime as dt
import gzip
import html
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import urllib.request
from urllib.parse import urljoin, urlsplit

import rules

HERE = os.path.dirname(os.path.abspath(__file__))

# Операторы сезонной программы: GOV.UK, страница обновлена 16.03.2026
OPERATORS = {
    'agri-hr.com': 'AGRI-HR', 'concordia.org.uk': 'Concordia (UK) Ltd', 'fruitfuljobs.com': 'Fruitful Jobs',
    'hopslaboursolutions.com': 'HOPS Labour Solutions Ltd', 'pro-force.co.uk': 'Pro-Force Limited',
    'rerecruitment.com': 'RE Recruitment',
}
OFFICIAL = {
    'gov.uk': 'GOV.UK', 'mehnat.tj': 'mehnat.tj', 'mfa.tj': 'mfa.tj', 'iom.int': 'IOM',
    'mrc-tajikistan.org': 'MRC', 'make-it-in-germany.com': 'Make it in Germany', 'arbeitsagentur.de': 'Bundesagentur für Arbeit',
    'enbek.kz': 'enbek.kz', 'gov.kz': 'gov.kz', 'iskur.gov.tr': 'İŞKUR', 'mohre.gov.ae': 'MOHRE', 'mol.gov.qa': 'MOL Qatar',
}
# приметные слова официальных адресов, которые любят копировать
BRANDS = {
    'agrihr': 'agri-hr.com', 'fruitfuljobs': 'fruitfuljobs.com', 'hopslabour': 'hopslaboursolutions.com',
    'proforce': 'pro-force.co.uk', 'rerecruitment': 'rerecruitment.com', 'concordiauk': 'concordia.org.uk',
    'concordiavisa': 'concordia.org.uk', 'concordiajob': 'concordia.org.uk', 'concordiawork': 'concordia.org.uk',
    'govuk': 'gov.uk', 'ukgov': 'gov.uk', 'ukvisa': 'gov.uk', 'iomint': 'iom.int', 'iomtajik': 'iom.int',
    'mehnattj': 'mehnat.tj', 'makeitingermany': 'make-it-in-germany.com',
}
CHATS = ('t.me', 'telegram.me', 'telegram.dog', 'wa.me', 'whatsapp.com', 'instagram.com', 'facebook.com', 'fb.com',
         'vk.com', 'tiktok.com', 'ok.ru', 'imo.im', 'viber.com', 'threads.net')
SHORT = ('bit.ly', 'clck.ru', 'tinyurl.com', 'goo.su', 'is.gd', 'cutt.ly', 'vk.cc', 'u.to', 'rb.gy', 't.co', 't.ly', 'shorturl.at', 'ow.ly')
FREE = ('docs.google.com', 'forms.gle', 'sites.google.com', 'wixsite.com', 'weebly.com', 'blogspot.com', 'github.io', 'tilda.ws',
        'taplink.cc', 'linktr.ee', 'ucoz.ru', 'ucoz.net', 'webflow.io', 'netlify.app', 'vercel.app', 'pages.dev', 'web.app', 'my1.ru',
        'forms.yandex.ru', 'typeform.com', 'jotform.com', 'wordpress.com', 'mystrikingly.com')
TLD = ('com|net|org|info|biz|uk|co|ru|su|рф|tj|kz|uz|kg|tm|by|ua|de|pl|cz|sk|hr|lt|lv|ee|eu|tr|ae|qa|jp|kr|us|ca|me|io|app|dev|pro|'
       'site|online|xyz|top|shop|store|club|work|works|jobs|job|live|life|space|website|tech|cc|link|click|world|agency|center|'
       'group|company|gov|int|edu|example|ws|in|cn|fr|it|es|nl|se|no|fi|dk|at|ch|ro|bg|ge|am|az|il|icu|vip|fun|cloud|today|gle|ly|gd|to|im|ms')
URL = re.compile(rf'(?<![@\w.-])(?:https?://[^\s<>"«»]+|(?:[\w-]+\.)+(?:{TLD})(?![\w-])(?:/[^\s<>"«»]*)?)', re.I)
TWO = re.compile(r'\.(?:co|com|org|net|gov|ac|edu)\.[a-z]{2}$')
UA = 'Mozilla/5.0 (compatible; HushyorBot/1.0; job-offer safety check)'

# Учебные страницы: полностью вымышленные, зона .example в интернете не существует
DEMO_OFFICIAL = {'greenfield-seasonal.example': 'Greenfield Seasonal'}
DEMO = {
    'greenfie1d-seasonal-jobs.example': (12, '''<title>Greenfield Seasonal. Работа в Великобритании</title>
        <h1>Сбор ягод на ферме</h1><p>Зарплата £3900 в месяц. Оформляем визу Skilled Worker для работы на ферме.</p>
        <p>Виза гарантирована за 10 дней.</p><p>За сертификат спонсорства CoS оплатите £650 на карту менеджера.</p>'''),
    'greenfield-seasonal.example': (2900, '''<title>Greenfield Seasonal</title><h1>Сезонная работа на ферме</h1>
        <p>Договор и условия жилья выдаём до выезда. С работников плату за трудоустройство не берём.</p>'''),
}


class Bad(Exception):
    pass


def find(text):
    out = []
    for m in URL.finditer(text):
        u = m.group().rstrip('.,;:!?)»]\'"')
        if u not in out:
            out.append(u)
    return out


def split(url):
    url = url.strip()
    if not re.match(r'https?://', url, re.I):
        url = 'https://' + url
    try:
        p = urlsplit(url)
        host = (p.hostname or '').rstrip('.').lower()
        port = p.port
    except ValueError:
        raise Bad('url')
    if not host or '.' not in host and ':' not in host or p.username or p.password or port not in (None, 80, 443) or len(url) > 2000:
        raise Bad('url')
    try:
        host = host.encode('idna').decode('ascii')
    except UnicodeError:
        raise Bad('url')
    return url, p, host


def base(host):
    parts = host.split('.')
    return '.'.join(parts[-3:]) if TWO.search(host) and len(parts) > 2 else '.'.join(parts[-2:])


def inside(host, names):
    return next((n for n in names if host == n or host.endswith('.' + n)), None)


def official(host):
    d = DEMO_OFFICIAL if host.endswith('.example') else {**OPERATORS, **OFFICIAL}
    n = inside(host, d)
    return (n, d[n]) if n else None


def _dist(a, b):
    if abs(len(a) - len(b)) > 2:
        return 9
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def lookalike(host):
    """Похож на официальный адрес, но не он."""
    if official(host) or inside(host, CHATS + SHORT + FREE):
        return None
    fix = str.maketrans('013457', 'oieast')
    try:
        shown = host.encode('ascii').decode('idna')
    except UnicodeError:
        shown = host
    shown = shown.translate(str.maketrans('аеорсухіј', 'aeopcyxij'))
    whole = re.sub(r'[^a-z0-9]', '', shown)
    variants = {whole, whole.translate(fix), whole.replace('1', 'l').translate(fix)}
    if host.endswith('.example'):
        return 'greenfield-seasonal.example' if any('greenfieldseasonal' in v for v in variants) else None
    for b, real in BRANDS.items():
        if any(b in v for v in variants):
            return real
    name = base(shown).split('.')[0]
    for real in OPERATORS:
        r = real.split('.')[0]
        if len(r) >= 7 and _dist(name.translate(fix), r) <= 2:
            return real
    return None


# ---------- безопасная загрузка страницы ----------
def _public_ip(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        raise Bad('dns')
    ips = [i[4][0] for i in infos]
    if not ips or not all(ipaddress.ip_address(i.split('%')[0]).is_global for i in ips):
        raise Bad('private')
    return next((i for i in ips if ':' not in i), ips[0])


def fetch(url, limit=1_200_000, timeout=8):
    """Возвращает (конечный адрес, html). Каждый переход проверяется заново."""
    try:
        return _fetch(url, limit, timeout, ssl.create_default_context())
    except ssl.SSLCertVerificationError:
        # У многих сайтов неполный сертификат. Мы только читаем открытый текст и ничего не отправляем.
        ctx = ssl.create_default_context()
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        return _fetch(url, limit, timeout, ctx)


def _fetch(url, limit, timeout, ctx):
    for _ in range(5):
        url, p, host = split(url)
        tls = p.scheme == 'https'
        port = 443 if tls else 80
        ip = _public_ip(host, port)
        sock = socket.create_connection((ip, port), timeout)
        try:
            if tls:
                sock = ctx.wrap_socket(sock, server_hostname=host)
            c = http.client.HTTPConnection(host, port, timeout=timeout)
            c.sock = sock
            path = (p.path or '/') + ('?' + p.query if p.query else '')
            path = re.sub(r'[^\x21-\x7e]', lambda m: ''.join('%%%02X' % b for b in m.group().encode()), path)
            c.request('GET', path, headers={'Host': host, 'User-Agent': UA, 'Accept': 'text/html,*/*;q=0.5',
                                            'Accept-Language': 'ru,tg;q=0.9,en;q=0.7', 'Accept-Encoding': 'identity', 'Connection': 'close'})
            r = c.getresponse()
            if r.status in (301, 302, 303, 307, 308) and r.getheader('Location'):
                url = urljoin(url, r.getheader('Location'))
                continue
            body = r.read(limit)
            ctype = r.getheader('Content-Type') or ''
            if r.status >= 400:
                raise Bad('status')
            if 'html' not in ctype and 'text' not in ctype:
                return url, ''
            m = re.search(r'charset=["\']?([\w-]+)', ctype) or re.search(r'charset=["\']?([\w-]+)', body[:3000].decode('latin1'))
            try:
                return url, body.decode(m.group(1) if m else 'utf-8', 'replace')
            except LookupError:
                return url, body.decode('utf-8', 'replace')
        finally:
            sock.close()
    raise Bad('redirects')


def to_text(h):
    h = re.sub(r'(?is)<(script|style|noscript|svg|template)\b.*?</\1>', ' ', h)
    h = re.sub(r'(?is)<!--.*?-->', ' ', h)
    h = re.sub(r'(?i)<(br|/p|/div|/li|/h\d|/tr|/td|/section|/span|/a|/button)\b[^>]*>', '\n', h)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', h))
    return re.sub(r'\s*\n\s*', '\n', re.sub(r'[ \t\r\f\v]+', ' ', t)).strip()[:60000]


# ---------- возраст сайта ----------
def _days(s):
    m = re.search(r'(\d{4})-(\d\d)-(\d\d)', s)
    return (dt.date.today() - dt.date(*map(int, m.groups()))).days if m else None


def age(host):
    """Сколько дней назад зарегистрирован домен. None, если узнать не удалось."""
    d = base(host)
    if d.endswith(('.ru', '.su', '.xn--p1ai')):
        try:
            with socket.create_connection(('whois.tcinet.ru', 43), 6) as s:
                s.sendall((d + '\r\n').encode())
                buf = b''
                while (x := s.recv(4096)) and len(buf) < 20000:
                    buf += x
            m = re.search(r'created:\s*(\S+)', buf.decode('utf-8', 'replace'))
            return _days(m.group(1)) if m else None
        except OSError:
            return None
    try:
        q = urllib.request.Request('https://rdap.org/domain/' + d, headers={'Accept': 'application/rdap+json', 'User-Agent': UA})
        with urllib.request.urlopen(q, timeout=9) as r:
            j = json.loads(r.read(400_000))
        return next((_days(e['eventDate']) for e in j.get('events', []) if e.get('eventAction') == 'registration'), None)
    except Exception:
        return None


# ---------- главное ----------
def check(url):
    """Словарь: host, flags [(id, цитата)], facts {age, official, like, read}, demo"""
    typed = url.strip().lower()
    url, p, host = split(url)
    flags, facts = [], {'age': None, 'official': None, 'like': None, 'read': None}
    res = {'host': host, 'show': host, 'via': None, 'flags': flags, 'facts': facts, 'demo': host.endswith('.example')}

    def add(k, quote=''):
        if k not in [f[0] for f in flags]:
            flags.append((k, quote))

    if re.fullmatch(r'[\d.]+|.*:.*', host):
        add('ip', host)
        if not ipaddress.ip_address(host).is_global:
            raise Bad('private')

    if res['demo']:
        days, page = DEMO.get(host, (None, None))
        facts['age'] = days
    else:
        page = None
        target = url
        if inside(host, ('t.me', 'telegram.me')):
            m = re.match(r'^/(?:s/)?([A-Za-z]\w{3,})(?:/(\d+))?/?$', p.path)
            if m:
                target = f'https://t.me/{m[1]}/{m[2]}?embed=1&mode=tme' if m[2] else f'https://t.me/s/{m[1]}'
        try:
            try:
                final, page = fetch(target)
            except OSError:
                if typed.startswith('http'):
                    raise
                final, page = fetch('http' + target[5:])  # человек написал адрес без https://
            fhost = split(final)[2]
            if inside(host, SHORT):
                add('short', host)
                if fhost != host:
                    res['via'] = host
            if fhost != host and not inside(host, CHATS):
                host = res['host'] = fhost
            if final.startswith('http://'):
                add('http')
        except Bad as e:
            if str(e) == 'private':
                raise
            facts['read'] = False
        except (OSError, http.client.HTTPException, ValueError):
            facts['read'] = False
        if inside(host, SHORT):
            add('short', host)

    off = official(host)
    if off:
        facts['official'] = off[1]
    else:
        like = lookalike(host)
        if like:
            facts['like'] = like
            add('fake', like)
    res['show'] = host
    if inside(host, CHATS):
        if not res['via'] and 1 < len(p.path) < 40:
            res['show'] = host + p.path.rstrip('/')
        add('chat', host)
    elif inside(host, FREE):
        add('free', host)
    elif not res['demo'] and 'ip' not in [f[0] for f in flags]:
        facts['age'] = age(host)
    if facts['age'] is not None and not off:
        if facts['age'] < 180:
            add('new')
        elif facts['age'] < 365:
            add('young')

    if page is not None:
        text = to_text(page)
        facts['read'] = len(text) > 200 or res['demo']
        if not off:
            res['text'] = text[:3000]  # пригодится ИИ, если правила ничего не найдут
            for k, quote in rules.flags_of(text, page=True):
                add(k, quote)
    return res


# ---------- реестр спонсоров Великобритании ----------
_reg = None
REG_DATE = '18.12.2026'


def _norm(s):
    s = re.sub(r'\(.*?\)', ' ', s.lower()).replace('&', ' and ')
    s = re.sub(r"[^\w\s]", ' ', s.replace("'", '').replace('’', ''))
    s = re.sub(r'\b(limited|ltd|llp|plc|lp|inc|llc|the|uk|co|company)\b', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def company(name):
    """('yes', [точные]) | ('like', [похожие]) | ('no', [])  в реестре GOV.UK"""
    global _reg
    if _reg is None:
        _reg = {}
        with gzip.open(os.path.join(HERE, 'data', 'sponsors.tsv.gz'), 'rt', encoding='utf-8') as f:
            for line in f:
                n, town, routes = line.rstrip('\n').split('\t')
                _reg.setdefault(_norm(n), []).append((n, town, routes))
    q = _norm(name)
    if len(q) < 2:
        return 'no', []
    if q in _reg:
        return 'yes', _reg[q][:3]
    words = q.split()
    hit = []
    if len(q) >= 4:
        for k, v in _reg.items():
            kw = k.split()
            if all(w in kw for w in words) or len(q) >= 7 and (k.startswith(q) or q.startswith(k + ' ') and len(k) >= 8):
                hit.append((abs(len(k) - len(q)), v[0]))
    hit.sort(key=lambda x: (x[0], x[1][0]))
    return ('like', [h[1] for h in hit[:4]]) if hit else ('no', [])
