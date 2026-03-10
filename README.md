# WarframeAucStalker

A Discord bot designed for Warframe merchants. It tracks specific items on `warframe.market` and automatically notifies you via Direct Message the moment a seller for your tracked item comes online in game.

## Features

- Background loop that continuously polls `warframe.market` API for auction statuses
- Tracks the online status (`ingame`) of specific sellers offering items you want
- Sends immediate Discord DMs containing the exact whisper string to copy/paste in game
- Slash commands and direct message commands to manage your personal watchlist
- Persistent watchlist tracking

## Tech Stack

- Python 3.10+
- `discord.py` (Discord bot framework)
- `requests` (API interactions)
- `pandas` (data handling)

## Prerequisites

- Python 3.10 or higher
- A Discord Bot Token (from the Discord Developer Portal)

## Installation

1. Clone this repository:
```bash
git clone https://github.com/Naguroka/WarframeAucStalker.git
cd WarframeAucStalker
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure your bot token:
   - Copy `token.example.ini` to `token.ini`
   - Paste your Discord bot token under the `[discord]` header.

## Usage

**Start the bot:**
```bash
python main.py
```

**Commands:**
Interact with the bot in Discord via DMs or Slash Commands to add URLs of the auctions you wish to stalk. The bot will handle the rest.

## Project Structure

```
WarframeAucStalker/
  main.py             # Core Discord bot and polling logic
  token.example.ini   # Configuration template
  requirements.txt    # Python dependencies
```
