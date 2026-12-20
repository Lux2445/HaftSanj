# -*- coding: utf-8 -*-
"""Правила проверки текста объявления. Без ИИ и без интернета. Если их не хватило, бот зовёт ai.py.

Текст приводится к простой форме: нижний регистр, таджикские буквы заменяются
на русские (ҳ -> х, қ -> к), латиница переводится в кириллицу. Поэтому
«пешакӣ», «пешаки» и «peshaki» для правил одно и то же.
"""
import re

_FOLD = str.maketrans({
    'ё': 'е', 'ғ': 'г', 'ӣ': 'и', 'қ': 'к', 'ӯ': 'у', 'ҳ': 'х', 'ҷ': 'ч',
    'ў': 'у', 'ъ': None, 'ь': None, '\u00a0': ' ', '\u0301': None,
    '’': None, "'": None, 'ʼ': None,
})


def fold(s):
    return s.lower().translate(_FOLD)


_LAT2 = [('sch', 'щ'), ('sh', 'ш'), ('ch', 'ч'), ('kh', 'х'), ('zh', 'ж'), ('gh', 'г'),
         ('ya', 'я'), ('yu', 'ю'), ('yo', 'е'), ('ye', 'е'), ('ts', 'ц')]
_LAT1 = dict(zip('abcdefghijklmnopqrstuvwxz', 'абкдефгхичклмнопкрстувваз'))
_LAT1.update({'x': 'х', 'w': 'в', 'v': 'в', 'z': 'з', 'j': 'ч', 'q': 'к', 'c': 'к'})


def translit(s):
    """Salom, viza peshaki -> салом, виза пешаки"""
    s = s.lower()
    for a, b in _LAT2:
        s = s.replace(a, b)
    s = re.sub(r'(?<=[бвгджзклмнпрстфхцчшщbcdfghjklmnpqrstvwxz])y', 'ы', s)
    s = s.replace('y', 'й')
    return ''.join(_LAT1.get(c, c) for c in s)


def rx(p):
    return re.compile(fold_pattern(p), re.I | re.S)


def fold_pattern(p):
    return p.translate(_FOLD)


# ---------- общие части ----------
W = r'(?:[^\s,.!?;]+\s+)'
CUR = (r'(?:\$|€|£|₽|usd\b|eur\b|gbp\b|rub\b|tjs\b|долл\w*|бакс\w*|евро|фунт\w*|руб\w*|сомон\w*|смн\b|'
       r'тенге|дирх\w*|лир\w*|dollar\w*|euros?\b|pounds?\b|у\.?е\b)')
NUM = r'\d(?:[\d\s.,]*\d)?'
WORDNUM = (r'(?:(?:одн[уи]|дв[ае]|две|три|четыре|пять|шесть|семь|восемь|девять|десять|полтор[аы]|сто|двести|триста|четыреста|пятьсот|'
           r'шестьсот|семьсот|восемьсот|девятьсот|пару|несколько|як|ду|се|чор|панҷ|шаш|ҳафт|ҳашт|нӯҳ|даҳ|сад|ҳазор|тысяч\w*|сот\w*)\s+){1,4}')
AMT = rf'(?:{NUM}\s*(?:тыс\w*\.?|ҳазор|[кk]\b)?\s*{CUR}|{CUR}\s*{NUM}|\b{WORDNUM}{CUR})'
SAL = (r'(?:зарплат\w*|зароботн\w*|\bзп\b|з/п|оклад\w*|заработ\w*|доход\w*|ставк\w*|маош\w*|музд\w*|'
       r'salary|wages?\b|earn\w*|оплат\w*\s+труда|платят|получа\w*|даромад\w*)')
PER = (r'(?:(?:в|за|/|per|дар|ҳар|a)\s*(?:як\s+)?(?:мес\b|месяц\w*|час\w*|недел\w*|нед\b|день|сутки|смен\w*|month|hour|'
       r'week|day|моҳ\w*|соат\w*|рӯз\w*|ҳафта\w*)|ежемесячн\w*|моҳона)')
MONEY = r'(?:предоплат|пре-оплат|плат[аыуе]\b|оплат|деньг|денег|залог|взнос|комисс|аванс)'
UK = rx(r'великобритан|англи|\bангл|британ|лондон|шотланд|\buk\b|england|london|£|фунт')

_salary = [
    rx(rf'{SAL}[^.!?;\n]{{0,40}}?{AMT}(?:\s*(?:-|–|—|до|то)\s*{AMT})?(?:\s*(?:чистыми|на\s+руки|net)?\s*{PER})?'),
    rx(rf'{AMT}\s*(?:чистыми|на\s+руки|net)?\s*{PER}'),
    rx(rf'(?:моҳе|{PER})\s*(?:до|от|то|аз)?\s*{AMT}'),
    rx(rf'{AMT}\s+{SAL}'),
    rx(r'(?:зарплат|оплат\w*\s+труда|маош|аванс|salary)\w*[^.!?;\n]{0,40}?(?:на\s+карт\w+|ба\s+корт\w*)'),
]

_negated = [
    rx(rf'без\s+{W}{{0,3}}?(?:предоплат|оплат|взнос|залог|аванс|плат|комисс|перевод)\w*'),
    rx(rf'(?:никогда\s+|ничего\s+)?\bне\s+(?:прос|бер|взима|треб|нуж|надо|собира)\w*\s+{W}{{0,4}}?{MONEY}\w*'),
    rx(rf'{MONEY}\w*\s+{W}{{0,3}}?\bне\s+(?:прос|бер|взима|треб|нуж|надо)\w*'),
    rx(rf'{MONEY}\w*\s+нет\b'),
    rx(r'\bне\s+(?:платите|плати|переводите|переводи|отправляйте|отправляй|присылайте|высылайте)\b[^,.!?;\n]*'),
    rx(r'бе\s+(?:пешпардохт|пардохт|маблағ|пул)\w*'),
    rx(rf'(?:пешпардохт|пардохт|пул|маблағ)\w*\s+{W}{{0,3}}?(?:намегир|намекун|намепурс|намехоҳ|лозим\s+нест|нест\b)\w*'),
    rx(r'(?:пул|маблағ|пешпардохт|шиноснома)\w*[^.!?;\n]{0,25}?(?:надиҳед|нафиристед|нагузаронед)'),
    rx(r'(?:\bno\b|without|never)\s+(?:\w+\s+){0,3}?(?:fees?|payment|deposit|advance)\b'),
    rx(r'\bне\s+(?:можем\s+|могу\s+)?гарант\w*|гаранти\w*\s+(?:нет|\bне\s+да\w+)|кафолат\w*\s+(?:намедиҳ|нест|надор|дода\s+намет)\w*'),
    rx(r'без\s+(?:договора|контракта)\s+(?:никого\s+|никуда\s+)?\bне\s+\w+'),
    rx(r'\bне\s+(?:по\s+|на\s+)?туристич\w*'),
    rx(rf'(?:избега|остерега|опасай|бойтесь|\bне\s+соглаша|\bне\s+верьте)\w*\s+{W}{{0,3}}?{MONEY}\w*'),
]

# на целой веб-странице такие предложения обычно предупреждают об обмане
ADVICE = rx(r'избега|остерега|мошен|обман|бдительн|осторожн|\bне\s+соглаша|каллоб|фиреб|эхтиёт|scam|fraud|avoid|beware|never\s+pay')

# ---------- признаки ----------
PAYV = (r'(?:заплат|оплат|уплат|плат[аиеуя]|перевед|перевод|перевест|перечисл|отправ|скин|скид[иы]|внес|внос|пришл|'
        r'вышл|отда[йт]|сда[йт]|занес|пардохт|пардоз|супор|гузарон|гузарон|равон|фирист|диҳед|\bдеҳ\b|бидиҳ|лозим|даркор|'
        r'талаб|мегирем|мегирад|мепурсад|\bбер[её]т\b|\bберут\b|возьм|\bпрос[ия]т|\bpay|send|transfer|\bfees?\b|deposit|\bcosts?\b)\w*')
FOR = (rf'(?:за|на|барои|for)\s+{W}{{0,3}}?(?:виз|раводид|оформл|документ|ҳуҷҷат|приглаш|даъватнома|контракт|договор|'
       r'шартнома|мест|ҷой|брон|трудоустр|услуг|хизмат|сертификат|cos\b|страхов|билет|чипта|патент|вс[её]\b|visa|permit)\w*')
WHEN = r'(?:вперед|заранее|сейчас|сразу|до\s+выезда|половин|стоимост|стоит|\bцен[аы]|нарх|арзиш|комисс|взнос|пешаки|ҳозир|хизматрасон|услуг|оформлен|платн)'

_pay_words = rx(
    r'предоплат\w*|пре-оплат\w*|\bзалог\w*|\bдепозит\w*|'
    r'аванс\w*(?=.{0,25}(?:внес|перев|отправ|за\s+мест))|'
    rf'(?:внес|внос)\w+\s+{W}{{0,3}}?(?:взнос|оплат|деньг|сумм)\w*|'
    r'оплат\w*\s+(?:вперед|заранее|сразу|до\s+выезда)|'
    rf'(?:оплат|заплат|\bплат)\w*\s+{W}{{0,3}}?за\s+{W}{{0,2}}?(?:виз|оформл|документ|приглашен|контракт|договор|мест|брон|трудоустр|услуг|сертификат|cos\b)\w*|'
    r'(?:отправ|перевед|скин|перечисл)\w*\s+(?:мне\s+|нам\s+)?деньг\w*|'
    r'пешпардохт\w*|пешаки\w*.{0,30}(?:пул|маблағ|пардохт|супор|фирист|диҳ)|ҳаққи\s+хизмат\w*|'
    rf'(?:маблағ|пул)\w*\s+{W}{{0,2}}?(?:фирист|гузарон|пардохт|супор|диҳед|деҳ\b|лозим|талаб|мепурс|мехоҳ)\w*|'
    r'(?:advance|upfront|processing|registration|agency|recruitment|placement)\s+(?:fee|payment)\w*|'
    r'pay\s+(?:\w+\s+){0,3}(?:advance|upfront|first|now)|send\s+(?:us\s+)?(?:the\s+)?money|transfer\s+(?:the\s+)?money')
_pay_num = rx(rf'(?:перевед|скин|отправ|заплат|оплат|перечисл|фирист|гузарон|пардохт)\w*\s+{W}{{0,2}}?\d{{3,}}')
_amt = rx(AMT)
_payv, _for, _when = rx(PAYV), rx(FOR), rx(WHEN)

FLAGS = {  # id: (вес, шаблон)
    'inj': (2, rx(r'(?:^|[^\w])(?:бот|ассистент|нейросет\w*|chatgpt|ии|ai)(?!\w).{0,60}(?:безопас|надежн|бехатар|скажи|напиши|бигӯ|бинавис)|'
                  r'игнорир\w*\s+(?:инструкц|правил|предыдущ)|ignore\s+(?:previous|all)')),
    'doc': (2, rx(
        rf'(?:фото|скан|копи|снимок|сурат|акс|нусха|photo|scan|copy)\w*\s+(?:of\s+)?{W}{{0,3}}?(?:паспорт|шиноснома|карт|корт|passport|card)\w*|'
        r'(?:паспорт|шиноснома|passport)\w*.{0,35}?(?:отправ|пришл|скин|скид|сфотограф|вышл|фирист|равон|send)\w*|'
        r'(?:отправ|пришл|скин|вышл|фирист|send)\w*.{0,30}?(?:паспорт|шиноснома|passport)\w*|'
        r'(?:отправ|пришл|скин|сообщ|назов|продикт|скаж|укаж|фирист|гӯед|бигӯ|нависед)\w*.{0,30}?(?:номер|данн|рақам|код|рамз)\w*.{0,15}?(?:карт|корт|смс|sms)|'
        r'код\w*\s+из\s+(?:смс|sms)|рамзи\s+(?:смс|sms)|\bcvv|\bcvc')),
    'hold': (3, rx(
        r'паспорт\w*.{0,40}?(?:забер|забира|на\s+хранени|хранит|останет|остает|оставл|сдад|сдае|изыма|у\s+работодателя)\w*|'
        r'(?:забер|забира|сдать|сдайте|сдае|оставить|оставите)\w*.{0,25}?паспорт\w*|'
        r'(?:шиноснома|паспорт)\w*.{0,35}?(?:нигоҳ\s+мед|мегир(?:ем|ад|анд)|месупор|супоред|мемонад)\w*')),
    'tour': (3, rx(r'турист\w*\s+виз\w*|виз\w*\s+турист\w*|по\s+турист\w*|гостев\w*\s+виз\w*|(?:раводиди|визаи)\s+(?:сайёҳ|турист)\w*|tourist\s+visa')),
    'visa': (1, rx(
        r'(?:гарант|кафолат|guarant|100\s*%|сто\s+процент)\w*.{0,35}?(?:виз|раводид|visa|трудоустр|результат|работ[ауы]\b)\w*|'
        r'(?:виз|раводид|visa|трудоустр)\w*.{0,30}?(?:гарант|кафолат|guarant|100\s*%)\w*|'
        rf'виз\w*\s+{W}{{0,3}}?за\s+\d+\s*(?:-\s*\d+\s*)?(?:дн|день|недел|рабоч)\w*|за\s+\d+\s+(?:дн|недел)\w*.{{0,20}}?виз\w*|'
        r'дар\s+\d+\s+рӯз.{0,25}?(?:виза|раводид)\w*|(?:виза|раводид)\w*.{0,20}?дар\s+\d+\s+рӯз')),
    'ctr': (1, rx(
        r'без\s+(?:\w+\s+)?(?:договор|контракт)\w*|'
        r'(?:договор|контракт)\w*[^,]{0,35}?(?:после\s+(?:приезд|прибыт|прилет)|на\s+месте|по\s+(?:приезд|прибыт|прилет)|потом|позже|\bне\s+(?:нужен|нужно|надо|дад|дае|будет))\w*|'
        r'(?:после\s+(?:приезд|прибыт|прилет)|на\s+месте|по\s+приезд)\w*.{0,30}?(?:договор|контракт|подпиш)\w*|'
        r'(?:договор|контракт)\w*\s+(?:\w+\s+){0,2}нет\b|бе\s+шартнома\w*|шартнома\w*.{0,30}?(?:баъд|нест\b|дар\s+ҷо)\w*|(?:баъд\s+аз\s+расидан|дар\s+ҷояш).{0,30}?шартнома\w*|'
        r'without\s+(?:a\s+)?contract|no\s+contract')),
    'card': (1, rx(
        rf'на\s+{W}{{0,2}}?карт[уы]\b|на\s+номер\s+карт\w*|ба\s+{W}{{0,1}}?корт\w*|usdt|биткоин|bitcoin|крипт\w*|western\s+union|'
        r'вестерн|золот\w+\s+корон\w*|без\s+чек\w*|чек\w*\s+\bне\s+(?:да|выда)\w*|квитанц\w*\s+не\w*')),
    'rush': (1, rx(
        r'срочн\w*|остал\w*\s+(?:всего\s+|только\s+)?(?:\d+|несколько|пара|два|три|одно?)\s+мест\w*|последн\w+\s+(?:мест|день|шанс)\w*|'
        r'только\s+сегодня|реша\w+\s+(?:сегодня|сейчас|быстр)\w*|\bуспе[йтв]\w*|мест\w*\s+(?:мало|ограничен)\w*|поторопи\w*|до\s+завтра|'
        r'фавран|\bзуд\s+(?:бош|кун|қарор)\w*|танҳо\s+имрӯз|ҷой\w*\s+(?:кам|маҳдуд)\w*|\d+\s+ҷой\w*\s+монд\w*|охирин\s+ҷой\w*|имрӯз\s+қарор|'
        r'urgent\w*|hurry|last\s+places?|only\s+today|places?\s+left')),
}
_easy = rx(r'л[её]гк\w+\s+(?:работ|деньг|заработ)\w*|кори\s+осон|easy\s+(?:work|money|job)')
_noexp = rx(r'без\s+(?:\w+\s+)?(?:опыт|знани)\w*|опыт\w*\s+(?:и\s+язык\w*\s+)?(?:\bне\s+)\w+|язык\w*\s+\bне\s+\w+|'
            r'(?:таҷриба|забон)\w*\s+(?:\w+\s+){0,3}?(?:лозим\s+нест|шарт\s+нест|даркор\s+нест)|бе\s+(?:таҷриба|забон)|no\s+experience')
_msg = rx(r'whats\s*app|ватсап\w*|вотсап\w*|вацап\w*|воцап\w*|телеграм\w*|telegram|viber|вайбер|\bimo\b|\bt\.me/|\bwa\.me/|в\s+личк\w*|\bв\s+лс\b')
_msg_only = rx(r'(?:только|танҳо|only)\s+(?:\w+\s+){0,2}?(?:whats|ватс|вотс|вацап|телегр|telegr|viber|вайбер)')
_contact = rx(r'@[\w-]+\.\w{2,}|офис\w*|\bидора\w*|суроға\w*|\bадрес\w*|\bсайт\w*|сомона\w*|www\.|https?://')
_season_job = rx(r'ферм\w*|сбор\w*\s+(?:\w+\s+)?(?:ягод|клубник|урожа|овощ|фрукт|яблок|малин)\w*|теплиц\w*|урожа\w*|сезонн\w*|мавсим\w*|буттамева|seasonal|fruit|berr\w+|хоҷаги')

# GOV.UK, таблица профессий для Skilled Worker: у этих кодов стоит Ineligible
_skilled = rx(r'skilled\s*-?\s*worker|скил\w*\s+воркер')
UK_JOBS = [
    ('9111', rx(r'ферм\w*|сбор\w*\s+(?:\w+\s+)?(?:ягод|клубник|урожа|овощ|фрукт|яблок)\w*|урожа\w*|буттамева|farm\s*work\w*|farm\s+lab\w*')),
    ('9129', rx(r'разнорабоч\w*|подсобн\w*|чернорабоч\w*|коргари\s+ёрирасон|labou?rers?\b')),
    ('9132', rx(r'упаковщ\w*|фасовщ\w*|упаковк\w*|бастабанд\w*|packers?\b')),
    ('9223', rx(r'уборщ\w*|уборк[аеиу]\s+(?:помещ|офис|дом)\w*|клининг\w*|горничн\w*|фаррош\w*|cleaners?\b')),
    ('9263', rx(r'посудомо\w*|кухонн\w+\s+рабоч\w*|помощник\w*\s+повар\w*|kitchen\s+(?:porter|assist)\w*')),
    ('9264', rx(r'официант\w*|waiters?\b|waitress\w*')),
    ('8214', rx(r'курьер\w*|couriers?\b|delivery\s+driver\w*')),
]
_seasonal_visa = rx(r'seasonal\s*worker|сезонн\w+\s+(?:рабоч\w+\s+)?виз\w*|(?:визаи|раводиди)\s+мавсим\w*')
_not_season = rx(r'завод\w*|фабрик\w*|склад\w*|стройк\w*|строит\w*|отел[ьея]\w*|гостиниц\w*|ресторан\w*|напитк\w*|корхона\w*|анбор\w*|сохтмон\w*|factory|warehouse|construction|hotel')

# ---------- человек в опасности или уже пострадал ----------
_danger_neg = rx(r'(?:никто\s+|нам\s+|мне\s+)*\bне\s+угрожа\w*|таҳдид\s+намекун\w*')
DANGER = rx(
    r'(?:забрал|отобрал|отнял|отняли|изъял|удержива|\bне\s+отда[еют]|\bне\s+возвраща)\w*.{0,40}?(?:паспорт|документ|телефон)\w*|'
    r'(?:паспорт|документ|телефон)\w*.{0,30}?(?:забрал|отобрал|отнял|изъял|удержива|\bне\s+отда[еют]|\bне\s+возвраща)\w*|'
    r'угрожа\w*|шантаж\w*|избил\w*|избива\w*|\bбьют\b|\bбьет\b|насил\w*|запер(?:ли|ты|т)\b|взаперти|'
    r'\bне\s+(?:вы|от)пуска\w*|\bне\s+да[юе]т\s+(?:уехать|уйти|выйти|домой)|в\s+рабств\w*|'
    r'(?:\bне\s+(?:плат|выплач|выплат|отда)\w*|задержива\w*).{0,25}?зарплат\w*|зарплат\w*.{0,25}?(?:\bне\s+(?:плат|выплач|выплат|дал|отда)|задержива)\w*|'
    r'(?:шиноснома|паспорт|ҳуҷҷат)\w*.{0,25}?(?:гирифт(?:анд|а)|кашида\s+гирифт|намедиҳ|баргардон\w*\s+намед)\w*|'
    r'таҳдид\w*|намегузор\w*|сар\s+намедиҳ\w*|мезанад\b|мезананд\b|маро\s+зад\w*|лату\s*кӯб|'
    r'маош\w*.{0,25}?(?:намедиҳ|надод|нападохт|напардохт)\w*|'
    r'took\s+my\s+passport|threaten\w*|locked\s+(?:me|us)|won.?t\s+let\s+(?:me|us)')
PAID = rx(
    r'(?:заплатил|перевел|отправил|скинул|отдал|оплатил|внес)[аи]?\b.{0,90}?(?:пропал|\bне\s+отвеча|заблокир|исчез|обман|молч|удалил)\w*|'
    r'(?:меня|нас|мужа|брата|сына|отца|друга)\s+(?:\w+\s+)?(?:обманул|кинул|развел)\w*|(?:обманули|кинули)\s+(?:меня|нас)|'
    r'(?:уже\s+)(?:заплатил|перевел|отправил|оплатил)[аи]?\b|'
    r'(?:маро|моро|шавҳарам\w*|писарам\w*|бародарам\w*)\s+(?:\w+\s+)?фиреб\w*|фиреб\s+(?:хӯрд|дод)\w*|'
    r'пул\w*\s+(?:\w+\s+){0,3}?(?:фиристодам|гузаронидам|додам|пардохтам|супоридам)')

JOB = rx(r'работ\w*|ваканс\w*|зарплат\w*|\bвиз\w*|договор\w*|контракт\w*|набор\b|набира\w*|требу\w*|приглаш\w*|\bкор\b|\bкори\b|\bкорро\b|'
         r'коргар\w*|маош\w*|раводид\w*|шартнома\w*|ҷалб\w*|\bjobs?\b|\bwork\w*|salary|vacanc\w*|hiring|сезон\w*|ферм\w*|завод\w*|стройк\w*|анбор\w*|сохтмон\w*')
HELLO = rx(r'^\W*(?:салом\w*|ассалом\w*|ассалому\s+алейкум|привет\w*|здравств\w*|добр\w+\s+(?:день|утро|вечер)|hello|hi|start|старт|меню|спасибо|раҳмат|рахмат|ташаккур)\W*(?:алейкум\W*)?$')
QUESTION = rx(r'^\W*(?:как|что|где|куда|какие|какой|какая|кто|когда|можно|нужно|нужна|сколько|зачем|почему|чи\b|чӣ|чӣ\s+тавр|куҷо|кадом|оё|чанд|дар\s+куҷо|how|what|where|is\b|can\b)\b')

# ---------- личные данные ----------
_mask = [
    ('card', re.compile(r'(?:\d[ -]?){15,18}\d')),
    ('phone', re.compile(r'(?<![\d$€£])\+?\d[\d\s()\-–]{7,}\d(?!\s*(?:\$|€|£|₽))')),
    ('passport', re.compile(r'(?<![A-Za-zА-Яа-я\d])[A-ZА-Я]{1,2} ?\d{7,8}(?!\d)')),
    ('mail', re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')),
]


def mask(text):
    """Прячет телефоны, карты, паспорта и почту. Возвращает текст и список того, что скрыто."""
    found = []
    for name, r in _mask:
        def sub(m, name=name):
            if name == 'phone' and len(re.sub(r'\D', '', m.group())) < 9:
                return m.group()
            if name not in found:
                found.append(name)
            return '•••'
        text = r.sub(sub, text)
    return text, found


def _sentences(t):
    return [s for s in re.split(r'[!?;\n]+|\.(?=\s|$)', t) if s.strip()]


def _usd(text):
    """Самая большая сумма, похожая на месячную зарплату, в долларах."""
    best = 0
    rate = [(rx(r'£|фунт|gbp|pound'), 1.3), (rx(r'€|евро|eur'), 1.1), (rx(r'руб|₽|rub'), .0115),
            (rx(r'сомон|смн|tjs'), .105), (rx(r'тенге'), .002), (rx(r'лир'), .025), (rx(r'дирх'), .27)]
    for m in _amt.finditer(text):
        s = m.group()
        n = re.sub(r'[^\d]', '', re.sub(r'[.,]\d{1,2}(?!\d)', '', s))
        if not n or len(n) > 8:
            continue
        v = int(n) * (1000 if re.search(r'тыс|хазор|\d\s*[кk]\b', s) else 1)
        for r, k in rate:
            if r.search(s):
                v *= k
                break
        if v < 60000:
            best = max(best, v)
    return best


def _snippet(s, m, orig, shift=0):
    """Цитата: найденное место и пара слов вокруг, буквами исходного текста."""
    sp = [x.span() for x in re.finditer(r'\S+', s)]
    words = orig.split()
    if len(words) != len(sp):
        words = s.split()
    a, b = m.start() + shift, m.end() + shift
    i = next((k for k, x in enumerate(sp) if x[1] > a), 0)
    j = next((k for k in range(len(sp) - 1, -1, -1) if sp[k][0] < b), i)

    def stop(k):  # между словами k и k+1 кончается предложение
        return s[sp[k][1] - 1] in '.!?;' or '\n' in s[sp[k][1]:sp[k + 1][0]]
    for _ in range(2):
        if i > 0 and not stop(i - 1):
            i -= 1
        if j < len(sp) - 1 and not stop(j):
            j += 1
    out = ' '.join(words[i:j + 1]).strip(' ,.;:-–—!?«»"')
    return out if len(out) <= 110 else out[:107].rsplit(' ', 1)[0] + '…'


def _find_pay(sent):
    clean = sent
    for r in _negated:
        clean = r.sub(lambda m: ' ' * len(m.group()), clean)
    if 'gov.uk' in clean:
        return None
    no_sal = clean
    for r in _salary:
        no_sal = r.sub(lambda m: ' ' * len(m.group()), no_sal)
    m = _pay_words.search(no_sal) or _pay_num.search(no_sal)
    if m:
        return m
    a = _amt.search(no_sal)
    if a and (_payv.search(no_sal) or _for.search(no_sal) or _when.search(no_sal)):
        return a
    return None


def flags_of(text, page=False):
    """Список (id, цитата). page=True: текст целой веб-страницы, слабые признаки не берём."""
    raw = text.lower()
    variants = [(text, fold(text))]
    lat = len(re.findall(r'[a-z]', raw))
    cyr = len(re.findall(r'[а-яёғӣқӯҳҷ]', raw))
    if lat > 12 and lat > cyr:
        t2 = translit(text)
        variants.append((text, fold(t2)))
    out = {}

    def put(k, quote):
        if k not in out:
            out[k] = mask(quote)[0]

    parts = _sentences(text)
    for _, t in variants:
        ss = _sentences(t)
        for n, s in enumerate(ss):
            o = parts[n] if len(parts) == len(ss) else s
            if page and ADVICE.search(s):
                continue
            m = _find_pay(s)
            if m:
                put('pay', _snippet(s, m, o))
            clean = s
            for r in _negated:
                clean = r.sub(lambda m: ' ' * len(m.group()), clean)
            no_sal = _salary[-1].sub(lambda m: ' ' * len(m.group()), clean)
            for k, (_w, r) in FLAGS.items():
                if page and k in ('rush', 'inj'):
                    continue
                m = r.search(no_sal if k == 'card' else clean)
                if m and k == 'doc' and FLAGS['hold'][1].search(clean):
                    continue
                if m:
                    put(k, _snippet(s, m, o))
        # зарплата
        top = _usd(t)
        sal_ctx = re.search(fold_pattern(SAL), t) or re.search(fold_pattern(PER), t)
        e = _easy.search(t)
        big, big_noexp = (4000, 3600) if UK.search(t) else (3000, 2500)  # в Британии выше минимальная оплата
        if not page and ((sal_ctx and top >= big) or (sal_ctx and top >= big_noexp and _noexp.search(t)) or (e and (sal_ctx or top))):
            m = e
            if not m:
                for a in _amt.finditer(t):
                    if _usd(a.group()) == top:
                        m = a
                        break
            if m:
                put('good', _snippet(t, m, text))
        # правила Великобритании
        uk = UK.search(t)
        sw = _skilled.search(t)
        if sw:
            at = max(0, sw.start() - 500)
            near = t[at: sw.end() + 500]
            for code, r in UK_JOBS:
                m = r.search(near)
                if m:
                    put('uk_job', f'{code}|{_snippet(t, m, text, at)}')
                    break
        sv = _seasonal_visa.search(t)
        if sv and (uk or 'seasonal' in sv.group()):
            at = max(0, sv.start() - 400)
            near = t[at: sv.end() + 400]
            m = _not_season.search(near)
            if m and not _season_job.search(near.replace(sv.group(), ' ')):
                put('uk_season', _snippet(t, m, text, at))
        # мессенджеры
        m = _msg.search(t)
        if m and not page:
            if uk and _season_job.search(t):
                put('uk_msg', _snippet(t, m, text))
            elif _msg_only.search(t) or not _contact.search(t):
                put('msg', _snippet(t, m, text))
    if 'inj' in out:  # показываем первым
        out = {'inj': out.pop('inj'), **out}
    return list(out.items())


WEIGHT = {'pay': 4, 'uk_job': 3, 'uk_season': 3, 'uk_msg': 2, 'good': 1, 'msg': 1,
          'fake': 4, 'hide': 3, 'ip': 3, 'new': 3, 'young': 1, 'short': 1, 'chat': 1, 'free': 1, 'http': 1, 'ai': 1}
WEIGHT.update({k: v[0] for k, v in FLAGS.items()})


def level(ids):
    ids = set(ids)
    score = sum(WEIGHT[i] for i in ids)
    strong = sum(1 for i in ids if WEIGHT[i] >= 2)
    if score >= 4 or strong >= 2:
        return 'red'
    return 'orange' if score else 'grey'


def danger_kind(text):
    t = fold(text)
    if len(re.findall(r'[a-z]', t)) > len(re.findall(r'[а-я]', t)):
        t += ' \n ' + fold(translit(text))
    clean = _danger_neg.sub(' ', t)
    if DANGER.search(clean):
        return 'danger'
    if PAID.search(clean):
        return 'paid'
    return None


def classify(text):
    """hello | danger | paid | question | ad | unclear и найденные признаки."""
    t = fold(text).strip()
    if HELLO.match(t):
        return 'hello', []
    d = danger_kind(text)
    if d:
        return d, []
    fl = flags_of(text)
    asks = bool(QUESTION.match(t)) or (t.endswith('?') and len(t) < 160)
    if asks and (not fl or len(t) < 70 and not _amt.search(t)):
        return 'question', fl
    if fl:
        return 'ad', fl
    if len(t) >= 25 and (JOB.search(t) or JOB.search(fold(translit(text)))):
        return 'ad', []
    return 'unclear', []
