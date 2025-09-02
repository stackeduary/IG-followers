# Instagram Followers Tracker

A simple Python script to track who's not following you back on Instagram.

## Prerequisites

- Python 3.8+
- Poetry (Python package manager)
- Instagram account credentials

## Setup

1. **Install Poetry** (if you haven't already):
   ```bash
   curl -sSL https://install.python-poetry.org | python3 -
   ```

2. **Install project dependencies**:
   ```bash
   poetry install
   ```

3. **Configure environment variables**:
   Create a `.env` file in the project root with your Instagram credentials:
   ```
   INSTAGRAM_USERNAME=your_username
   INSTAGRAM_PASSWORD=your_password
   ```
   > ⚠️ **Important**: Never commit your `.env` file to version control.

## Usage

Run the script with Poetry:
```bash
poetry run python main.py
```

The script will generate two files:
- `followers.txt` - List of all your followers
- `following.txt` - List of all accounts you're following
- `not_following_back.txt` - List of accounts you follow that don't follow you back

## Notes
- The script may take a few minutes to run depending on the number of followers/following
- Instagram may temporarily block your account if you run the script too frequently
