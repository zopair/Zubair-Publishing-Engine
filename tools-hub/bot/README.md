# تشغيل البوت

## على ترمكس (أندرويد)

```bash
pkg install python -y
mkdir -p ~/.config/zopair-tools-bot
printf '%s' 'ضع-التوكن-هنا' > ~/.config/zopair-tools-bot/token
chmod 600 ~/.config/zopair-tools-bot/token
cd free-tools-hub/bot && python3 bot.py
```

أو من غير ملف: `TOOLS_BOT_TOKEN='...' python3 bot.py`

## إنه يفضل شغّال

```bash
pkg install tmux -y
termux-wake-lock
tmux new -s tools 'cd ~/free-tools-hub/bot && python3 bot.py'
```
- `termux-wake-lock` بيمنع النظام إنه يوقف ترمكس.
- tmux بيخلّي البوت شغّال بعد ما تقفل الشاشة: `tmux attach -t tools` ترجع له.
- في إعدادات أندرويد: شيل تحسين البطارية عن ترمكس (Battery → Unrestricted).

## ملاحظات

- التوكن مش في الريبو ولا في الكود: بيتقرأ من `~/.config/zopair-tools-bot/token` أو `TOOLS_BOT_TOKEN`.
- البوت بيقرأ `../tools.json` — لو ضفت أداة، أعد تشغيله.
- لو التوكن غلط أو اتلغى، البوت بيطبع رسالة الخطأ في التيرمنال ويفضل يحاول.
