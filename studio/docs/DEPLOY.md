# Deploy and wiring

## 1. Interface (static)

`mini-app/` is plain HTML/CSS/JS with no build step. It is served from GitHub
Pages as part of this repository, and by the engine when you run
`serve --ui mini-app`.

## 2. Engine

Any Linux box with Python 3.10+ and FFmpeg:

```bash
export ZVS_DATA=/var/lib/zvs
python3 -m zvs.cli voice --lang ar --install      # optional narration voice
python3 -m zvs.cli serve --host 0.0.0.0 --port 8080 --ui mini-app
```

Put it behind HTTPS and set that URL in the Mini App's Engine tab.

## 3. GPU worker

On a box with a card:

```bash
export ZVS_WORKER_TOKEN=<random string>
python3 -m zvs.worker_server --port 8090
```

On the engine:

```bash
export ZVS_WORKER_URL=https://gpu-box:8090
export ZVS_WORKER_TOKEN=<same string>
```

The worker prints the GPU it found and the model it chose for that memory. Pick
`http-worker` in the Mini App's advanced settings, or send `"engine":"http-worker"`.

## 4. Bot token (the one step only the owner can do)

Never requested in chat, never stored in the repo:

1. Open @BotFather, choose the bot, copy the token.
2. Put it in the vault, or on the engine host:
   ```bash
   printf '%s' "$BOT_TOKEN" > ~/.zvs/bot_token && chmod 600 ~/.zvs/bot_token
   ```
3. Start the bot:
   ```bash
   ZVS_ENGINE_URL=https://engine.example.com \
   ZVS_MINIAPP_URL=https://<pages>/studio/ \
   python3 bot/bot.py
   ```

The bot uses long polling, so it needs no public URL and registers no webhook.

## 5. Checks after deploy

```bash
curl -s https://engine.example.com/api/health
curl -s https://engine.example.com/api/engines     # drivers + model catalog
python3 -m unittest discover -s tests              # 21 tests
```
