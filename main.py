import instaloader
import os
from typing import List, Optional
from urllib.parse import unquote
import requests
import time
import random

class InstagramScraper:
    def __init__(self, username: str, password: Optional[str] = None, sessionid: Optional[str] = None, web_api_only: bool = False):
        self.L = instaloader.Instaloader()
        self.username = username
        self.password = password
        self.sessionid = sessionid
        self.profile = None
        self.web_api_only = web_api_only

    def login(self) -> bool:
        """Login to Instagram account. Prefer sessionid when available."""
        # Try to load a saved session first
        try:
            self.L.load_session_from_file(self.username)
            # Test if the loaded session is still valid
            test_result = self.L.test_login()
            if test_result is not None:
                self.profile = instaloader.Profile.from_username(self.L.context, self.username)
                print("ℹ️ Loaded valid session from file.")
                return True
            else:
                print("⚠️ Saved session is expired. Re-authenticating.")
        except FileNotFoundError:
            print("ℹ️ No session file found. Logging in with credentials.")
        except Exception as e:
            print(f"⚠️ Could not load session: {e}. Re-authenticating.")

        # If session loading fails, login with credentials
        try:
            if self.sessionid:
                print("🔑 Attempting login with session ID...")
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
                # Warm-up request to populate csrftoken and headers
                try:
                    resp = self.L.context._session.get('https://www.instagram.com/', timeout=15)
                    print(f"📡 Instagram homepage response: {resp.status_code}")
                    # also try a lightweight authed endpoint to confirm cookie works
                    auth_resp = self.L.context._session.get('https://www.instagram.com/api/v1/accounts/current_user/', timeout=15)
                    print(f"📡 Auth endpoint response: {auth_resp.status_code}")
                except Exception as e:
                    print(f"⚠️ Warmup requests failed: {e}")
                
                test_result = self.L.test_login()
                if test_result is None:
                    raise Exception("Session cookie is invalid or expired. Please get a fresh sessionid from your browser.")

                self.profile = instaloader.Profile.from_username(self.L.context, self.username)
                self.L.save_session_to_file()
                print("✅ Successfully authenticated with session ID!")
                return True

            if self.password:
                print("🔑 Attempting login with username/password...")
                self.L.login(self.username, self.password)
                self.profile = instaloader.Profile.from_username(self.L.context, self.username)
                self.L.save_session_to_file(self.username)
                print("✅ Successfully authenticated with password!")
                return True

        except Exception as e:
            print(f"❌ Error during login: {e}")
            if "Session cookie is invalid" in str(e):
                print("💡 Try getting a fresh sessionid from your browser:")
                print("   1. Open Instagram in browser and log in")
                print("   2. Open Developer Tools (F12)")
                print("   3. Go to Application → Cookies → instagram.com")
                print("   4. Copy the 'sessionid' value and update your .env file")
            return False

        print("❌ No valid credentials provided.")
        return False

    def get_followers(self) -> List[str]:
        """Get list of followers"""
        if not self.profile:
            if not self.login():
                return []
        if self.web_api_only:
            print("ℹ️ Using web API only for followers.")
            return self._fetch_followers_via_web_api(self.profile.userid)
        try:
            return [follower.username for follower in self.profile.get_followers()]
        except instaloader.exceptions.LoginRequiredException:
            # Fallback: use web API with current authenticated requests session
            print("⚠️ Login required when fetching followers via GraphQL. Falling back to web API.")
            return self._fetch_followers_via_web_api(self.profile.userid)
        except instaloader.exceptions.ConnectionException as e:
            # Covers 401 rate limits like "Please wait a few minutes before you try again."
            print(f"⚠️ GraphQL followers fetch failed: {e}. Falling back to web API.")
            return self._fetch_followers_via_web_api(self.profile.userid)

    def get_following(self) -> List[str]:
        """Get list of accounts being followed"""
        if not self.profile:
            if not self.login():
                return []
        if self.web_api_only:
            print("ℹ️ Using web API only for following.")
            return self._fetch_following_via_web_api(self.profile.userid)
        try:
            return [followee.username for followee in self.profile.get_followees()]
        except instaloader.exceptions.LoginRequiredException:
            print("⚠️ Login required when fetching following via GraphQL. Falling back to web API.")
            return self._fetch_following_via_web_api(self.profile.userid)
        except instaloader.exceptions.ConnectionException as e:
            print(f"⚠️ GraphQL following fetch failed: {e}. Falling back to web API.")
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
            'User-Agent': sess.headers.get('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36'),
            'Referer': 'https://www.instagram.com/',
            'Accept': 'application/json, text/plain, */*',
            'X-IG-App-ID': '936619743392459',  # Instagram web app id
            'X-Requested-With': 'XMLHttpRequest',
        }
        # If csrftoken is available in cookies, add it
        csrf = sess.cookies.get('csrftoken')
        if csrf:
            headers['X-CSRFToken'] = csrf
        else:
            print("⚠️ No CSRF token found in cookies")
        
        print(f"🔍 Making request to: {url}")
        print(f"🍪 Session cookies: {list(sess.cookies.keys())}")
        
        usernames: List[str] = []
        next_max_id: Optional[str] = None
        tries = 0
        backoff_attempt = 0
        while True:
            q = dict(params)
            if next_max_id:
                q['max_id'] = next_max_id
            resp = sess.get(url, params=q, headers=headers, timeout=20)
            
            print(f"📊 Response status: {resp.status_code}")
            if resp.status_code in (401, 403, 429):
                print(f"❌ Authentication/Rate limit error ({resp.status_code})")
                try:
                    error_data = resp.json()
                    print(f"📄 Error response: {error_data}")
                except:
                    print(f"📄 Error response text: {resp.text[:200]}...")
                return sorted(set(usernames))
            if resp.status_code != 200:
                print(f"⚠️ Web API responded with status {resp.status_code}")
                try:
                    error_data = resp.json()
                    print(f"📄 Error response: {error_data}")
                except:
                    print(f"📄 Error response text: {resp.text[:200]}...")
                return sorted(set(usernames))
            
            try:
                data = resp.json()
            except Exception as e:
                print(f"❌ Failed to parse JSON response: {e}")
                return sorted(set(usernames))
                
            users = data.get('users') or data.get('items') or []
            print(f"📈 Found {len(users)} users in this batch")
            
            for u in users:
                uname = u.get('username')
                if uname:
                    usernames.append(uname)
            next_max_id = data.get('next_max_id')
            if not next_max_id:
                print("✅ No more pages to fetch")
                break
            tries += 1
            if tries > 200:  # hard cap to avoid runaway
                print("⚠️ Hit maximum page limit")
                break
            # small delay between successful pages to be polite
            time.sleep(0.8 + random.uniform(0, 0.6))
        return sorted(set(usernames))

    def _fetch_followers_via_web_api(self, user_id: int) -> List[str]:
        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/followers/"
        return self._fetch_paginated(url, params={'count': 12})

    def _fetch_following_via_web_api(self, user_id: int) -> List[str]:
        url = f"https://www.instagram.com/api/v1/friendships/{user_id}/following/"
        return self._fetch_paginated(url, params={'count': 12})

def main():
    # Intentionally avoid load_dotenv() to prevent parse noise with complex passwords
    
    print("Instagram Follower/Following Scraper")
    print("----------------------------------")
    
    # First, try to parse the .env ourselves to support complex quoted values
    username = None
    password = None
    sessionid = None
    web_api_only = True  # default to web API to avoid GraphQL retries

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
                    if key in ("USE_WEB_API_ONLY",) and not web_api_only:
                        web_api_only = val.lower() in ("1", "true", "yes", "on")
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
    # Allow explicit override via env var
    env_web_only = os.getenv('USE_WEB_API_ONLY')
    if env_web_only is not None:
        web_api_only = env_web_only.lower() in ("1", "true", "yes", "on")

    if not username:
        print("❌ Missing USERNAME. Set one of: INSTAGRAM_USERNAME, IG_USERNAME, or USERNAME in your .env")
        return
    if not (password or sessionid):
        print("❌ Missing credentials. Provide either:\n"
              "   - IG_SESSIONID (recommended), or\n"
              "   - a password via INSTAGRAM_PASSWORD / IG_PASSWORD / PASSWORD")
        return

    scraper = InstagramScraper(username=username, password=password, sessionid=sessionid, web_api_only=web_api_only)
    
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
