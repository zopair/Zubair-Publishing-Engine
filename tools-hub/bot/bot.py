#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ZOPAIR free-tools Telegram bot.

Every button opens a working browser tool from tools.json — the same file the
site is built from. Adding a tool = add one entry to tools.json (+ its page).

Token: never in this file and never in the repo.
  - environment variable TOOLS_BOT_TOKEN, or
  - a file outside the repo (default ~/.config/zopair-tools-bot/token, mode 600)

Run:  python3 bot.py            (see README-bot.md for Termux)
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS_JSON = os.path.join(HERE, '..', 'tools.json')
DEFAULT_TOKEN_FILE = os.path.expanduser('~/.config/zopair-tools-bot/token')
API = 'https://api.telegram.org/bot%s/%s'


def load_catalogue(path=TOOLS_JSON):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    base = data['site_base']
    if not base.endswith('/'):
        base += '/'
    tools = []
    for t in data['tools']:
        tools.append({
            'slug': t['slug'],
            'ar': t['ar'],
            'en': t['en'],
            'desc_ar': t.get('desc_ar', ''),
            'cat': t['cat'],
            'url': base + 'tools/' + t['slug'] + '.html',
        })
    return base, tools


def token_from(token_file=None):
    tok = os.environ.get('TOOLS_BOT_TOKEN', '').strip()
    if tok:
        return tok
    path = token_file or os.environ.get('TOOLS_BOT_TOKEN_FILE', DEFAULT_TOKEN_FILE)
    try:
        with open(path, encoding='utf-8') as f:
            tok = f.read().strip()
    except OSError:
        sys.exit('No token. Set TOOLS_BOT_TOKEN or write it to %s (chmod 600).' % path)
    if not tok:
        sys.exit('Token file %s is empty.' % path)
    return tok


class Bot(object):
    def __init__(self, token, base, tools):
        self.token = token
        self.base = base
        self.tools = tools
        self.cats = []
        seen = set()
        for t in tools:
            if t['cat'] not in seen:
                seen.add(t['cat'])
                self.cats.append(t['cat'])
        self.offset = 0

    # ---------- transport ----------
    def call(self, method, **params):
        url = API % (self.token, method)
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(url, data=data)
        try:
            with urllib.request.urlopen(req, timeout=70) as r:
                payload = json.loads(r.read().decode())
            if not payload.get('ok'):
                print('API error %s: %s' % (method, payload.get('description')), file=sys.stderr)
                return None
            return payload.get('result')
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', 'replace')[:300]
            print('HTTP %s on %s: %s' % (e.code, method, body), file=sys.stderr)
            return None
        except Exception as e:  # network hiccup, timeout
            print('network error on %s: %s' % (method, e), file=sys.stderr)
            return None

    # ---------- keyboards ----------
    def home_keyboard(self):
        rows = []
        for i in range(0, len(self.cats), 2):
            row = []
            for cat in self.cats[i:i + 2]:
                n = len([t for t in self.tools if t['cat'] == cat])
                row.append({'text': '%s (%d)' % (cat, n), 'callback_data': 'cat:' + cat})
            rows.append(row)
        rows.append([{'text': 'كل الأدوات', 'url': self.base}])
        return {'inline_keyboard': rows}

    def tools_keyboard(self, tools, with_back=True):
        rows = []
        for t in tools[:40]:
            rows.append([{'text': t['ar'], 'url': t['url']}])
        if with_back:
            rows.append([{'text': '‹ رجوع', 'callback_data': 'home'}])
        return {'inline_keyboard': rows}

    # ---------- handlers ----------
    def welcome(self):
        return ('أدوات مجانية شغّالة على طول في المتصفح.\n'
                'دوس على أي أداة وهتفتح جاهزة للاستخدام — مفيش تقارير ولا كلام.\n\n'
                'اختار قسم، أو ابعت أي كلمة وهأدوّر لك على أداة.')

    def on_callback(self, cq):
        data = cq.get('data', '')
        cq_id = cq['id']
        msg = cq.get('message') or {}
        chat_id = (msg.get('chat') or {}).get('id')
        msg_id = msg.get('message_id')
        if data == 'home':
            self.call('answerCallbackQuery', callback_query_id=cq_id)
            self.call('editMessageText', chat_id=chat_id, message_id=msg_id,
                      text=self.welcome(), reply_markup=json.dumps(self.home_keyboard()))
            return
        if data.startswith('cat:'):
            cat = data[4:]
            self.call('answerCallbackQuery', callback_query_id=cq_id)
            tools = [t for t in self.tools if t['cat'] == cat]
            text = '%s — %d أداة\nدوس على الأداة اللي تفتح على طول.' % (cat, len(tools))
            self.call('editMessageText', chat_id=chat_id, message_id=msg_id, text=text,
                      reply_markup=json.dumps(self.tools_keyboard(tools)))
            return
        self.call('answerCallbackQuery', callback_query_id=cq_id)

    def search(self, q):
        q = q.strip().lower()
        if not q:
            return []
        hits = []
        for t in self.tools:
            hay = ' '.join([t['ar'], t['en'], t['desc_ar'], t['cat']]).lower()
            if q in hay:
                hits.append(t)
        return hits

    def on_message(self, m):
        chat_id = (m.get('chat') or {}).get('id')
        text = (m.get('text') or '').strip()
        if not chat_id or not text:
            return
        if text.startswith('/start') or text.startswith('/help'):
            self.call('sendMessage', chat_id=chat_id, text=self.welcome(),
                      reply_markup=json.dumps(self.home_keyboard()))
            return
        hits = self.search(text)
        if not hits:
            self.call('sendMessage', chat_id=chat_id,
                      text='مفيش أداة بالاسم ده. جرّب كلمة تانية زي: صور، PDF، JSON، QR، نص.',
                      reply_markup=json.dumps(self.home_keyboard()))
            return
        self.call('sendMessage', chat_id=chat_id,
                  text='لقيت %d أداة:' % len(hits),
                  reply_markup=json.dumps(self.tools_keyboard(hits, with_back=False)))

    # ---------- loop ----------
    def run(self):
        print('bot up: %d tools, %d categories, site %s' % (len(self.tools), len(self.cats), self.base))
        backoff = 1
        while True:
            updates = self.call('getUpdates', offset=self.offset, timeout=50,
                                allowed_updates=json.dumps(['message', 'callback_query']))
            if updates is None:
                time.sleep(min(backoff, 30))
                backoff = min(backoff * 2, 30)
                continue
            backoff = 1
            for u in updates:
                self.offset = max(self.offset, u['update_id'] + 1)
                try:
                    if 'callback_query' in u:
                        self.on_callback(u['callback_query'])
                    elif 'message' in u:
                        self.on_message(u['message'])
                except Exception as e:
                    print('handler error: %s' % e, file=sys.stderr)


def main():
    args = sys.argv[1:]
    token_file = None
    if '--token-file' in args:
        token_file = args[args.index('--token-file') + 1]
    base, tools = load_catalogue()
    Bot(token_from(token_file), base, tools).run()


if __name__ == '__main__':
    main()
