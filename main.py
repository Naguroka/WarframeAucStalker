import discord
from discord.ext import commands, tasks
import requests
import json
import os
import re
import configparser
import asyncio

# --- Configuration ---
CONFIG_FILE = 'token.ini'
JSON_FILE = 'auctions.json'

# --- Read Token from token.ini ---
config = configparser.ConfigParser()
if not os.path.exists(CONFIG_FILE):
    config['discord'] = {'token': 'YOUR_DISCORD_BOT_TOKEN_HERE'}
    with open(CONFIG_FILE, 'w') as configfile:
        config.write(configfile)
    print(f"'{CONFIG_FILE}' not found. A new one has been created. Please fill in your bot token and restart.")
    exit()
config.read(CONFIG_FILE)
TOKEN = config['discord']['token']

# --- Bot Setup ---
intents = discord.Intents.default()
intents.dm_messages = True # Required to listen for messages in DMs
bot = commands.Bot(command_prefix="/", intents=intents)

# --- Global Watchlist ---
watched_auctions = []

# --- Helper Functions ---
def load_auctions():
    global watched_auctions
    if os.path.exists(JSON_FILE):
        with open(JSON_FILE, 'r') as f:
            try: watched_auctions = json.load(f)
            except json.JSONDecodeError: watched_auctions = []
    else: watched_auctions = []

def save_auctions():
    with open(JSON_FILE, 'w') as f:
        json.dump(watched_auctions, f, indent=4)

def extract_auction_id(identifier: str):
    match = re.search(r'([0-9a-f]{24})', identifier)
    return match.group(1) if match else None

# --- Warframe.market API Call ---
def get_auction_details(auction_id: str):
    url = f"https://api.warframe.market/v1/auctions/entry/{auction_id}"
    try:
        response = requests.get(url, headers={"accept": "application/json"})
        response.raise_for_status()
        data = response.json().get('payload', {}).get('auction', {})
        
        if not data or data.get('closed', False):
            return None, "This auction is closed or could not be found."

        owner, item = data.get('owner', {}), data.get('item', {})
        item_name = "Unknown Item"
        item_type = item.get('type')

        if item_type == 'riven':
            weapon_name = item.get('weapon_url_name', 'Riven').replace('_', ' ').title()
            riven_name = item.get('name', 'Mod')
            item_name = f"{weapon_name} {riven_name}"
        elif 'weapon_url_name' in item and 'damage' in item:
            item_name = f"{item.get('damage')}% {item.get('element')} {item.get('weapon_url_name', '').replace('_', ' ').title()}"
        else:
            item_name = item.get('name', 'Unknown Item')

        return {"seller_name": owner.get('ingame_name'), "status": owner.get('status'), "item_name": item_name}, None
    except requests.RequestException as e:
        return None, f"API Error: {e}"

# --- Bot Events & Tasks ---
@bot.event
async def on_ready():
    print(f'🤖 Logged in as {bot.user}')
    load_auctions()
    if watched_auctions and not auction_check_loop.is_running():
        auction_check_loop.start()
        print(f"✅ Loaded {len(watched_auctions)} auction(s) and started monitoring.")
    else:
        print("📜 Watchlist is empty. Waiting for commands.")
    await bot.tree.sync()
    print("✨ Commands synced!")

@tasks.loop(seconds=30)
async def auction_check_loop():
    if not watched_auctions:
        print("Watchlist is now empty, stopping monitor task.")
        auction_check_loop.stop()
        return

    for auction in list(watched_auctions):
        details, error = get_auction_details(auction['auction_id'])
        if error:
            print(f"Error checking auction {auction['auction_id']}: {error}. Removing from list.")
            try:
                user = await bot.fetch_user(auction['user_id'])
                await user.send(f"⚠️ The auction for **{auction['item_name']}** is no longer valid and has been removed from your watchlist.")
            except (discord.NotFound, discord.Forbidden): pass
            watched_auctions.remove(auction)
            continue

        is_online = details['status'] == 'ingame'
        has_been_notified = auction.get('notified', False)

        if is_online and not has_been_notified:
            try:
                user = await bot.fetch_user(auction['user_id'])
                message = (
                    f"**{auction['item_name']}** is Available!\n"
                    f"```/w {auction['seller_name']} Hi!```\n"
                    f"**Reply `yes` to remove this from your watchlist.**"
                )
                await user.send(f"<@{auction['user_id']}> {message}")
                auction['notified'] = True
                print(f"✔️ Notified {user.name} for auction: {auction['item_name']}")
            except (discord.NotFound, discord.Forbidden):
                print(f"Could not send DM to user {auction['user_id']}.")
        
        elif not is_online and has_been_notified:
            auction['notified'] = False
            print(f" Seller for {auction['item_name']} is offline. Resetting notification status.")
    save_auctions()
    
@bot.event
async def on_message(message):
    # Only process messages in DMs that are from users (not the bot itself)
    if isinstance(message.channel, discord.DMChannel) and not message.author.bot:
        if message.content.lower().strip() == 'yes':
            # Find the most recently notified auction for this user
            notified_auctions = [
                a for a in watched_auctions 
                if a['user_id'] == message.author.id and a.get('notified')
            ]
            
            if notified_auctions:
                # To be safe, assume it's the last one that triggered a notification
                auction_to_remove = notified_auctions[-1]
                item_name = auction_to_remove['item_name']
                
                # Remove it from the main list
                watched_auctions.remove(auction_to_remove)
                save_auctions()
                
                await message.channel.send(f"✅ Removed **{item_name}** from your watchlist.")
            else:
                # If they say "yes" but nothing was recently notified.
                await message.channel.send("I couldn't find a recently notified auction to remove.")

# --- Discord Slash Commands ---
@bot.tree.command(name="watchlist", description="Shows all auctions you are currently watching.")
async def watchlist(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    user_auctions = [a for a in watched_auctions if a['user_id'] == interaction.user.id]
    
    if not user_auctions:
        await interaction.followup.send("Your watchlist is empty. Use `/watch` to add an item.", ephemeral=True)
        return

    embed = discord.Embed(title="Your Auction Watchlist", color=discord.Color.blue())
    description = ""
    for idx, auction in enumerate(user_auctions, 1):
        description += f"**{idx}. {auction['item_name']}**\n- Seller: `{auction['seller_name']}`\n"
    embed.description = description
    embed.set_footer(text="Use /unwatch [number] to remove an item.")
    await interaction.followup.send(embed=embed, ephemeral=True)

@bot.tree.command(name="unwatch", description="Removes an auction from your watchlist by its number.")
@discord.app_commands.describe(number="The number of the auction from your /watchlist.")
async def unwatch(interaction: discord.Interaction, number: int):
    await interaction.response.defer(ephemeral=True)
    user_auctions = [a for a in watched_auctions if a['user_id'] == interaction.user.id]

    if not 1 <= number <= len(user_auctions):
        await interaction.followup.send("❌ Invalid number. Please check your `/watchlist` for the correct number.", ephemeral=True)
        return

    # Get the actual auction to remove from the main list
    auction_to_remove = user_auctions[number - 1]
    item_name = auction_to_remove['item_name']
    
    watched_auctions.remove(auction_to_remove)
    save_auctions()
    
    await interaction.followup.send(f"✅ Successfully removed **{item_name}** from your watchlist.", ephemeral=True)

watch_group = discord.app_commands.Group(name="watch", description="Add an auction to your watchlist.")

@watch_group.command(name="auc", description="Track an auction by URL or ID.")
@discord.app_commands.describe(auction="The full auction URL or just the 24-character ID.")
async def watch_auc(interaction: discord.Interaction, auction: str):
    await interaction.response.defer(ephemeral=True)
    
    auction_id = extract_auction_id(auction)
    if not auction_id:
        await interaction.followup.send("❌ Invalid auction URL or ID.", ephemeral=True)
        return

    if any(a['auction_id'] == auction_id and a['user_id'] == interaction.user.id for a in watched_auctions):
        await interaction.followup.send("ℹ️ You are already watching this auction.", ephemeral=True)
        return

    details, error = get_auction_details(auction_id)
    if error:
        await interaction.followup.send(f"❌ Could not add auction: {error}", ephemeral=True)
        return

    watched_auctions.append({"auction_id": auction_id, "user_id": interaction.user.id, "seller_name": details['seller_name'], "item_name": details['item_name'], "notified": False})
    save_auctions()
    await interaction.followup.send(f"✅ Now watching **{details['item_name']}**. I'll DM you when `{details['seller_name']}` is online!", ephemeral=True)

    if not auction_check_loop.is_running():
        auction_check_loop.start()
        print("▶️ Watchlist is no longer empty. Starting monitor task.")

bot.tree.add_command(watch_group)

# --- Run the Bot ---
if __name__ == "__main__":
    if TOKEN == 'YOUR_DISCORD_BOT_TOKEN_HERE':
        print("🛑 Please set your bot token in the 'token.ini' file.")
    else:
        bot.run(TOKEN)