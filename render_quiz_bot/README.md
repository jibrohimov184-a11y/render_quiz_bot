# Render Quiz Bot

This is a minimal Telegram quiz bot prepared to deploy on Render.com.

## Steps to deploy

1. Create a GitHub repository and push these files to it.
2. On Render.com create a new **Web Service** and connect the repository.
3. Set environment variable `BOT_TOKEN` in Render (your Telegram Bot token).
4. Deploy. Render will run `start.sh` which starts the bot.

## Files

- `bot.py` — bot code
- `questions.json` — example tests
- `requirements.txt` — Python dependencies
- `start.sh` — start script
