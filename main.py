import instaloader
import os
from typing import List, Optional
from urllib.parse import unquote
import requests

class InstagramScraper:
    def __init__(self, username: str, password: Optional[str] = None, sessionid: Optional[str] = None):
        self.L = instaloader.Instaloader()
        self.username = username
        self.password = password
        self.sessionid = sessionid
        self.profile = None

    def login(self) -> bool:
        """Login to Instagram account. Prefer sessionid when available."""
        # Try to load a saved session first
        try:
            self.L.load_session_from_file(self.username)
            self.profile = instaloader.Profile.from_username(self.L.context, self.username)
            print("ℹ️ Loaded session from file.")
            return True
        except FileNotFoundError:
            print("ℹ️ No session file found. Logging in with credentials.")
        except Exception as e:
            print(f"⚠️ Could not load session: {e}. Re-authenticating.")

        # If session loading fails, login with credentials
        try:
            if self.sessionid:
                # Decode if URL-encoded (common when copied from browser storage)
                sid = unquote(self.sessionid)
                self.L.context.log("Importing session cookie.")
                self.L.context._session.cookies.set('sessionid', sid, domain='.instagram.com')
                if ':' in sid:
                    ds_user_id = sid.split(':', 1)[0]
                    if ds_user_id.isdigit():
                        self.L.context._session.cookies.set('ds_user_id', ds_user_id, domain='.instagram.com')
                
                # Verify login with the new cookie
                self.L.context.username = self.username
                if self.L.test_login() is None:
                    raise Exception("Session cookie is invalid or expired.")

                self.profile = instaloader.Profile.from_username(self.L.context, self.username)
                self.L.save_session_to_file()
                return True

            if self.password:
                self.L.login(self.username, self.password)
                self.profile = instaloader.Profile.from_username(self.L.context, self.username)
                self.L.save_session_to_file(self.username)
                return True

        except Exception as e:
            print(f"Error during login: {e}")
            return False

        return False

    def get_followers(self) -> List[str]:
        """Get list of followers"""
        if not self.profile:
            if not self.login():
                return []
        try:
            return [follower.username for follower in self.profile.get_followers()]
        except instaloader.exceptions.LoginRequiredException:
            # Fallback: use web API with current authenticated requests session
            return self._fetch_followers_via_web_api(self.profile.userid)

    def get_following(self) -> List[str]:
        """Get list of accounts being followed"""
        if not self.profile:
            if not self.login():
                return []
        try:
            return [followee.username for followee in self.profile.get_followees()]
        except instaloader.exceptions.LoginRequiredException:
            return self._fetch_following_via_web_api(self.profile.userid)

    def save_to_file(self, data: List[str], filename: str) -> None:
        """Save data to a text file"""
        with open(filename, 'w') as f:
            for item in data:
                f.write(f"{item}\n")
        print(f"Saved {len(data)} items to {os.path.abspath(filename)}")

    def _auth_session(self) -> requests.Session:
        # Use Instaloader's session with cookies and headers
        return self.L.context._session

    def _fetch_paginated(self, url: str, params: dict) -> List[str]:
        sess = self._auth_session()
        headers = {
            'User-Agent': sess.headers.get('User-Agent', 'Mozilla/5.0'),
            'Referer': 'https://www.instagram.com/',
        }
        usernames: List[str] = []
        next_max_id: Optional[str] = None
        tries = 0
        while True:
            q = dict(params)
            if next_max_id:
                q['max_id'] = next_max_id
            resp = sess.get(url, params=q, headers=headers, timeout=20)
            if resp.status_code != 200:
                break
            data = resp.json()
            users = data.get('users') or data.get('items') or []
            for u in users:
                uname = u.get('username')
                if uname:
                    usernames.append(uname)
            next_max_id = data.get('next_max_id')
            if not next_max_id:
                break
            tries += 1
            if tries > 200:  # hard cap to avoid runaway
                break
        return sorted(set(usernames))

    def _fetch_followers_via_web_api(self, user_id: int) -> List[str]:
        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/followers/"
        return self._fetch_paginated(url, params={'count': 50})

    def _fetch_following_via_web_api(self, user_id: int) -> List[str]:
        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/following/"
        return self._fetch_paginated(url, params={'count': 50})

def main():
    # Intentionally avoid load_dotenv() to prevent parse noise with complex passwords
    
    print("Instagram Follower/Following Scraper")
    print("----------------------------------")
    
    # First, try to parse the .env ourselves to support complex quoted values
    username = None
    password = None
    sessionid = None

    # Fallback: manually parse .env if dotenv failed (e.g., due to complex quoting)
    if os.path.exists('.env'):
        try:
            with open('.env', 'r') as f:
                for raw_line in f:
                    line = raw_line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip()
                    # Strip only outermost matching quotes if present
                    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                        val = val[1:-1]
                    if key in ("INSTAGRAM_USERNAME", "IG_USERNAME", "USERNAME") and not username:
                        username = val
                    if key in ("INSTAGRAM_PASSWORD", "IG_PASSWORD", "PASSWORD") and not password:
                        password = val
                    if key in ("IG_SESSIONID", "INSTAGRAM_SESSIONID") and not sessionid:
                        sessionid = val
        except Exception as e:
            print(f"Warning: Failed to parse .env manually: {e}")

    # If still missing, fall back to existing environment variables
    if not username:
        username = (
            os.getenv('INSTAGRAM_USERNAME')
            or os.getenv('IG_USERNAME')
            or os.getenv('USERNAME')
        )
    if not password:
        password = (
            os.getenv('INSTAGRAM_PASSWORD')
            or os.getenv('IG_PASSWORD')
            or os.getenv('PASSWORD')
        )
    if not sessionid:
        sessionid = os.getenv('IG_SESSIONID') or os.getenv('INSTAGRAM_SESSIONID')

    if not username:
        print("❌ Missing USERNAME. Set one of: INSTAGRAM_USERNAME, IG_USERNAME, or USERNAME in your .env")
        return
    if not (password or sessionid):
        print("❌ Missing credentials. Provide either:\n"
              "   - IG_SESSIONID (recommended), or\n"
              "   - a password via INSTAGRAM_PASSWORD / IG_PASSWORD / PASSWORD")
        return

    scraper = InstagramScraper(username=username, password=password, sessionid=sessionid)
    
    if scraper.login():
        print("✅ Successfully logged in!")
        
        print("\nFetching followers...")
        followers = scraper.get_followers()
        scraper.save_to_file(followers, "followers.txt")
        
        print("\nFetching following...")
        following = scraper.get_following()
        scraper.save_to_file(following, "following.txt")
        
        # Find people you follow who don't follow you back
        not_following_back = sorted(set(following) - set(followers))
        scraper.save_to_file(not_following_back, "not_following_back.txt")
        
        print("\n✅ Done! Check the generated text files for results.")
    else:
        print("❌ Failed to log in. Please check your credentials and try again.")

if __name__ == "__main__":
    main()
