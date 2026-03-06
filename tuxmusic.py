#!/usr/bin/env python3
import argparse
import json
import os
import sys
import time
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import urllib.request
import urllib.error
from urllib.parse import urljoin
import readline
import shutil

BASE_URL = "https://tuxmusic.vercel.app/"
MANIFEST_URL = urljoin(BASE_URL, "manifest.json")
CACHE_FILE = Path.home() / ".cache" / "tuxmusic" / "manifest.json"
CACHE_DURATION = 3600
CONFIG_DIR = Path.home() / ".config" / "tuxmusic"
CONFIG_FILE = CONFIG_DIR / "config.json"

class TuxMusicPlayer:
    def __init__(self, no_cache: bool = False):
        self.no_cache = no_cache
        self.manifest = None
        self.artists = []
        self.tracks = []
        self.current_track = None
        self.current_process = None
        self._load_config()
        self._load_manifest()
        self._find_audio_player()
    
    def _load_config(self):
        self.config = {
            'player': 'auto',
            'download_dir': str(Path.home() / 'Music' / 'TuxMusic'),
            'volume': 100
        }
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, 'r') as f:
                    self.config.update(json.load(f))
            except:
                pass
    
    def _save_config(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def _find_audio_player(self):
        if self.config['player'] != 'auto':
            self.audio_player = self.config['player']
            return
        
        players = ['mpv', 'vlc', 'ffplay', 'mplayer', 'aplay']
        for player in players:
            if shutil.which(player):
                self.audio_player = player
                return
        self.audio_player = None
    
    def _fetch_manifest(self) -> Dict:
        url = f"{MANIFEST_URL}?t={int(time.time() * 1000)}"
        try:
            with urllib.request.urlopen(url) as response:
                return json.loads(response.read().decode('utf-8'))
        except Exception as e:
            print(f"Error fetching manifest: {e}", file=sys.stderr)
            sys.exit(1)
    
    def _load_manifest(self):
        if not self.no_cache and CACHE_FILE.exists():
            cache_age = time.time() - CACHE_FILE.stat().st_mtime
            if cache_age < CACHE_DURATION:
                try:
                    with open(CACHE_FILE, 'r') as f:
                        self.manifest = json.load(f)
                        self.artists = self.manifest.get('artists', [])
                        self.tracks = self.manifest.get('tracks', [])
                        return
                except:
                    pass
        
        self.manifest = self._fetch_manifest()
        self.artists = self.manifest.get('artists', [])
        self.tracks = self.manifest.get('tracks', [])
        
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CACHE_FILE, 'w') as f:
            json.dump(self.manifest, f)
    
    def _format_time_remaining(self, timer_value: Optional[str]) -> str:
        if timer_value is None:
            return "Released"
        try:
            timer_str = timer_value.replace('Z', '+00:00')
            release = datetime.fromisoformat(timer_str)
            now = datetime.now(release.tzinfo)
            if release <= now:
                return "Released"
            delta = release - now
            days = delta.days
            hours = delta.seconds // 3600
            minutes = (delta.seconds % 3600) // 60
            if days > 0:
                return f"{days}d {hours}h"
            elif hours > 0:
                return f"{hours}h {minutes}m"
            else:
                return f"{minutes}m"
        except:
            return "Released"
    
    def _play_with_player(self, url: str):
        if not self.audio_player:
            print("No audio player found. Install mpv, vlc, or ffplay")
            return False
        
        if self.current_process:
            self.current_process.terminate()
            self.current_process = None
        
        try:
            if self.audio_player == 'mpv':
                self.current_process = subprocess.Popen(['mpv', '--no-video', url])
            elif self.audio_player == 'vlc':
                self.current_process = subprocess.Popen(['vlc', '--intf', 'rc', '--play-and-exit', url])
            elif self.audio_player == 'ffplay':
                self.current_process = subprocess.Popen(['ffplay', '-nodisp', '-autoexit', url])
            elif self.audio_player == 'mplayer':
                self.current_process = subprocess.Popen(['mplayer', '-novideo', url])
            elif self.audio_player == 'aplay':
                temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
                temp_file.close()
                subprocess.run(['ffmpeg', '-i', url, '-f', 'wav', temp_file.name])
                self.current_process = subprocess.Popen(['aplay', temp_file.name])
            return True
        except Exception as e:
            print(f"Error playing: {e}")
            return False
    
    def stop(self):
        if self.current_process:
            self.current_process.terminate()
            self.current_process = None
            print("Playback stopped")
    
    def play_track(self, track_name: str, artist_nick: Optional[str] = None):
        tracks = self.tracks
        if artist_nick:
            tracks = [t for t in tracks if t['artistNick'] == artist_nick]
        
        track = next((t for t in tracks if t['name'] == track_name or t['title'] == track_name), None)
        if not track:
            print(f"Track '{track_name}' not found")
            return
        
        audio_url = urljoin(BASE_URL, f'/author/{track["artistNick"]}/songs/{track["name"]}/track.mp3')
        print(f"▶ Playing: {track['title']} by {track['artistName']}")
        self.current_track = track
        self._play_with_player(audio_url)
    
    def download_track(self, track_name: str, artist_nick: Optional[str] = None):
        tracks = self.tracks
        if artist_nick:
            tracks = [t for t in tracks if t['artistNick'] == artist_nick]
        
        track = next((t for t in tracks if t['name'] == track_name or t['title'] == track_name), None)
        if not track:
            print(f"Track '{track_name}' not found")
            return
        
        audio_url = urljoin(BASE_URL, f'/author/{track["artistNick"]}/songs/{track["name"]}/track.mp3')
        artist_dir = Path(self.config['download_dir']) / track['artistName']
        artist_dir.mkdir(parents=True, exist_ok=True)
        
        filename = f"{track['title']}.mp3"
        filename = "".join(c for c in filename if c.isalnum() or c in (' ', '-', '_', '.', '(', ')'))
        filepath = artist_dir / filename
        
        print(f"Downloading: {track['title']}")
        try:
            def progress(block_num, block_size, total_size):
                downloaded = block_num * block_size
                if total_size > 0:
                    percent = min(100, downloaded * 100 / total_size)
                    bar = '█' * int(percent/2) + '░' * (50 - int(percent/2))
                    sys.stdout.write(f'\r[{bar}] {percent:.1f}%')
                    sys.stdout.flush()
            
            urllib.request.urlretrieve(audio_url, filepath, progress)
            print(f"\n✓ Saved to: {filepath}")
        except Exception as e:
            print(f"\n✗ Error: {e}")

class TuxMusicCLI:
    def __init__(self, player: TuxMusicPlayer):
        self.player = player
        self.current_view = 'home'
        self.selected_index = 0
        self.filtered_items = []
    
    def clear_screen(self):
        os.system('clear' if os.name == 'posix' else 'cls')
    
    def print_header(self, title: str):
        width = shutil.get_terminal_size().columns
        print("╔" + "═" * (width-2) + "╗")
        print(f"║ {title:^{width-4}} ║")
        print("╠" + "═" * (width-2) + "╣")
    
    def print_footer(self):
        width = shutil.get_terminal_size().columns
        print("╠" + "═" * (width-2) + "╣")
        print("║ [1-9] Select  [p] Play  [d] Download  [s] Stop  [q] Quit  ║")
        print("╚" + "═" * (width-2) + "╝")
    
    def show_home(self):
        self.current_view = 'home'
        self.clear_screen()
        self.print_header("🏠 TUXMUSIC HOME")
        
        print("\n  📊 LIBRARY STATS")
        print(f"     Artists: {len(self.player.artists)}")
        print(f"     Tracks:  {len(self.player.tracks)}")
        
        upcoming = [t for t in self.player.tracks if t.get('timer')]
        if upcoming:
            print("\n  ⏱️  UPCOMING RELEASES")
            for i, track in enumerate(sorted(upcoming, key=lambda x: x['timer'])[:5], 1):
                timer = self.player._format_time_remaining(track['timer'])
                print(f"     {i}. {track['title']} - {track['artistName']} [{timer}]")
        
        popular_artists = sorted(self.player.artists, key=lambda x: x.get('trackCount', 0), reverse=True)[:5]
        if popular_artists:
            print("\n  🎤 POPULAR ARTISTS")
            for i, artist in enumerate(popular_artists, 1):
                print(f"     {i}. {artist['name']} ({artist.get('trackCount', 0)} tracks)")
        
        recent_tracks = self.player.tracks[-5:]
        if recent_tracks:
            print("\n  🎵 RECENT TRACKS")
            for i, track in enumerate(reversed(recent_tracks), 1):
                print(f"     {i}. {track['title']} - {track['artistName']}")
        
        print("\n  📁 SECTIONS")
        print("     [a] All Artists")
        print("     [t] All Tracks")
        print("     [g] Browse by Genre")
        print("     [u] Upcoming Releases")
        
        self.print_footer()
    
    def show_artists(self):
        self.current_view = 'artists'
        self.filtered_items = sorted(self.player.artists, key=lambda x: x['name'].lower())
        self._show_list("🎤 ALL ARTISTS", self.filtered_items, 
                       lambda a: f"{a['name']} ({a.get('trackCount', 0)} tracks)")
    
    def show_tracks(self, tracks: Optional[List] = None, title: str = "🎵 ALL TRACKS"):
        if tracks is None:
            tracks = self.player.tracks
        self.current_view = 'tracks'
        self.filtered_items = sorted(tracks, key=lambda x: x['title'].lower())
        self._show_list(title, self.filtered_items,
                       lambda t: f"{t['title']} - {t['artistName']} [{t['genre']}]")
    
    def show_genres(self):
        genres = {}
        for track in self.player.tracks:
            genre = track['genre']
            if genre not in genres:
                genres[genre] = []
            genres[genre].append(track)
        
        self.current_view = 'genres'
        self.filtered_items = list(genres.keys())
        self._show_list("🎵 BROWSE BY GENRE", self.filtered_items)
    
    def show_genre_tracks(self, genre: str):
        tracks = [t for t in self.player.tracks if t['genre'].lower() == genre.lower()]
        self.show_tracks(tracks, f"🎵 {genre} TRACKS")
    
    def show_upcoming(self):
        now = datetime.now().astimezone()
        upcoming = [t for t in self.player.tracks if t.get('timer')]
        upcoming = [t for t in upcoming if self._is_upcoming(t.get('timer'), now)]
        self.show_tracks(sorted(upcoming, key=lambda x: x['timer']), "⏱️ UPCOMING RELEASES")
    
    def _is_upcoming(self, timer: Optional[str], now: datetime) -> bool:
        if timer is None:
            return False
        try:
            timer_str = timer.replace('Z', '+00:00')
            release = datetime.fromisoformat(timer_str)
            return release > now
        except:
            return False
    
    def _show_list(self, title: str, items: List, formatter: Optional[callable] = None):
        self.clear_screen()
        self.print_header(title)
        
        if not items:
            print("\n  No items found")
            self.print_footer()
            return
        
        start_idx = max(0, self.selected_index - 10)
        end_idx = min(len(items), start_idx + 20)
        
        for i in range(start_idx, end_idx):
            prefix = "→" if i == self.selected_index else " "
            if formatter:
                text = formatter(items[i])
            else:
                text = str(items[i])
            print(f" {prefix} {i+1:3}. {text}")
        
        print(f"\n  Showing {start_idx+1}-{end_idx} of {len(items)}")
        self.print_footer()
    
    def show_artist_detail(self, artist):
        self.clear_screen()
        self.print_header(f"🎤 {artist['name']}")
        
        print(f"\n  Nickname: {artist['nick']}")
        if artist.get('description'):
            print(f"  Description: {artist['description']}")
        if artist.get('website'):
            print(f"  Website: {artist['website']}")
        print(f"  Profile Picture: {'✓' if artist.get('hasProfile') else '✗'}")
        print(f"  Total Tracks: {artist.get('trackCount', 0)}")
        
        artist_tracks = [t for t in self.player.tracks if t['artistNick'] == artist['nick']]
        if artist_tracks:
            print("\n  TRACKS:")
            for i, track in enumerate(sorted(artist_tracks, key=lambda x: x['title']), 1):
                timer = self.player._format_time_remaining(track.get('timer'))
                timer_str = f" [{timer}]" if timer != "Released" else ""
                print(f"     {i}. {track['title']}{timer_str}")
        
        self.print_footer()
        self.current_view = 'artist_detail'
        self.filtered_items = artist_tracks
    
    def show_track_detail(self, track):
        self.clear_screen()
        self.print_header(f"🎵 {track['title']}")
        
        print(f"\n  Artist: {track['artistName']} ({track['artistNick']})")
        print(f"  Genre: {track['genre']}")
        if track.get('description'):
            print(f"  Description: {track['description']}")
        print(f"  Cover: {'✓' if track.get('hasCover') else '✗'}")
        
        timer = track.get('timer')
        if timer:
            timer_status = self.player._format_time_remaining(timer)
            print(f"  Release: {timer} ({timer_status})")
        
        print("\n  ACTIONS:")
        print("     [p] Play now")
        print("     [d] Download")
        print("     [a] View artist")
        print("     [b] Back")
        
        self.print_footer()
        self.current_view = 'track_detail'
        self.filtered_items = [track]
    
    def handle_input(self, key: str):
        if key == 'q':
            self.player.stop()
            return False
        elif key == 'h' or key == 'H':
            self.show_home()
        elif key == 'a' or key == 'A':
            if self.current_view == 'home':
                self.show_artists()
            elif self.current_view == 'artist_detail' and self.filtered_items:
                artist = self.filtered_items[0] if isinstance(self.filtered_items[0], dict) and 'nick' in self.filtered_items[0] else None
                if artist:
                    self.show_artist_detail(artist)
        elif key == 't' or key == 'T':
            if self.current_view == 'home':
                self.show_tracks()
        elif key == 'g' or key == 'G':
            if self.current_view == 'home':
                self.show_genres()
        elif key == 'u' or key == 'U':
            if self.current_view == 'home':
                self.show_upcoming()
        elif key == 's' or key == 'S':
            self.player.stop()
        elif key == 'p' or key == 'P':
            if self.current_view == 'track_detail' and self.filtered_items:
                self.player.play_track(self.filtered_items[0]['name'], self.filtered_items[0]['artistNick'])
            elif self.current_view == 'tracks' and self.filtered_items and self.selected_index < len(self.filtered_items):
                track = self.filtered_items[self.selected_index]
                self.player.play_track(track['name'], track['artistNick'])
        elif key == 'd' or key == 'D':
            if self.current_view == 'track_detail' and self.filtered_items:
                self.player.download_track(self.filtered_items[0]['name'], self.filtered_items[0]['artistNick'])
            elif self.current_view == 'tracks' and self.filtered_items and self.selected_index < len(self.filtered_items):
                track = self.filtered_items[self.selected_index]
                self.player.download_track(track['name'], track['artistNick'])
        elif key == 'b' or key == 'B':
            if self.current_view == 'artist_detail':
                self.show_artists()
            elif self.current_view == 'track_detail':
                self.show_tracks()
            elif self.current_view == 'genres':
                self.show_home()
            elif self.current_view == 'tracks':
                self.show_home()
        elif key.isdigit():
            num = int(key)
            if 1 <= num <= 9 and self.filtered_items:
                idx = num - 1
                if idx < len(self.filtered_items):
                    if self.current_view == 'artists':
                        self.show_artist_detail(self.filtered_items[idx])
                    elif self.current_view == 'tracks':
                        self.show_track_detail(self.filtered_items[idx])
                    elif self.current_view == 'genres':
                        self.show_genre_tracks(self.filtered_items[idx])
        elif key == '\x1b[A':
            self.selected_index = max(0, self.selected_index - 1)
            self._refresh_current_view()
        elif key == '\x1b[B':
            if self.filtered_items:
                self.selected_index = min(len(self.filtered_items) - 1, self.selected_index + 1)
            self._refresh_current_view()
        
        return True
    
    def _refresh_current_view(self):
        if self.current_view == 'home':
            self.show_home()
        elif self.current_view == 'artists':
            self.show_artists()
        elif self.current_view == 'tracks':
            self.show_tracks(self.filtered_items)
        elif self.current_view == 'genres':
            self.show_genres()
        elif self.current_view == 'artist_detail' and self.filtered_items:
            if self.filtered_items and isinstance(self.filtered_items[0], dict) and 'nick' in self.filtered_items[0]:
                self.show_artist_detail(self.filtered_items[0])
        elif self.current_view == 'track_detail' and self.filtered_items:
            self.show_track_detail(self.filtered_items[0])
    
    def run(self):
        self.show_home()
        while True:
            try:
                key = sys.stdin.read(1)
                if not self.handle_input(key):
                    break
            except KeyboardInterrupt:
                self.player.stop()
                break
            except Exception as e:
                print(f"\nError: {e}")
                break

def main():
    parser = argparse.ArgumentParser(description='🎵 TuxMusic - Terminal Music Player')
    parser.add_argument('--no-cache', action='store_true', help='Bypass cache')
    parser.add_argument('--player', help='Specify audio player (mpv, vlc, ffplay)')
    
    subparsers = parser.add_subparsers(dest='command')
    
    parser_play = subparsers.add_parser('play', help='Play a track')
    parser_play.add_argument('track', help='Track name')
    parser_play.add_argument('--artist', help='Artist nickname')
    
    parser_dl = subparsers.add_parser('download', help='Download a track')
    parser_dl.add_argument('track', help='Track name')
    parser_dl.add_argument('--artist', help='Artist nickname')
    parser_dl.add_argument('--output', '-o', help='Output directory')
    
    parser_list = subparsers.add_parser('list', help='List tracks or artists')
    parser_list.add_argument('type', choices=['tracks', 'artists', 'upcoming'])
    parser_list.add_argument('--genre', help='Filter by genre')
    parser_list.add_argument('--artist', help='Filter by artist')
    
    parser_search = subparsers.add_parser('search', help='Search')
    parser_search.add_argument('query', help='Search query')
    
    parser_config = subparsers.add_parser('config', help='Configure player')
    parser_config.add_argument('--player', help='Set audio player')
    parser_config.add_argument('--download-dir', help='Set download directory')
    
    args = parser.parse_args()
    
    player = TuxMusicPlayer(no_cache=args.no_cache if hasattr(args, 'no_cache') else False)
    
    if hasattr(args, 'player') and args.player:
        player.config['player'] = args.player
        player._find_audio_player()
        player._save_config()
    
    if not args.command:
        cli = TuxMusicCLI(player)
        cli.run()
    elif args.command == 'play':
        player.play_track(args.track, args.artist)
        input("\nPress Enter to stop...")
        player.stop()
    elif args.command == 'download':
        if hasattr(args, 'output') and args.output:
            player.config['download_dir'] = args.output
        player.download_track(args.track, args.artist)
    elif args.command == 'list':
        if args.type == 'artists':
            for artist in sorted(player.artists, key=lambda x: x['name']):
                print(f"{artist['name']} - {artist.get('trackCount', 0)} tracks")
        elif args.type == 'tracks':
            tracks = player.tracks
            if args.artist:
                tracks = [t for t in tracks if t['artistName'] == args.artist]
            if args.genre:
                tracks = [t for t in tracks if t['genre'].lower() == args.genre.lower()]
            for track in sorted(tracks, key=lambda x: x['title']):
                timer = player._format_time_remaining(track.get('timer'))
                timer_str = f" [{timer}]" if timer != "Released" else ""
                print(f"{track['title']} - {track['artistName']}{timer_str}")
        elif args.type == 'upcoming':
            now = datetime.now().astimezone()
            for track in player.tracks:
                if track.get('timer'):
                    try:
                        release = datetime.fromisoformat(track['timer'].replace('Z', '+00:00'))
                        if release > now:
                            timer = player._format_time_remaining(track['timer'])
                            print(f"{track['title']} - {track['artistName']} [{timer}]")
                    except:
                        pass
    elif args.command == 'search':
        query = args.query.lower()
        for track in player.tracks:
            if (query in track['title'].lower() or 
                query in track['artistName'].lower() or 
                query in track['genre'].lower()):
                timer = player._format_time_remaining(track.get('timer'))
                timer_str = f" [{timer}]" if timer != "Released" else ""
                print(f"🎵 {track['title']} - {track['artistName']}{timer_str}")
    elif args.command == 'config':
        if args.player:
            player.config['player'] = args.player
        if args.download_dir:
            player.config['download_dir'] = args.download_dir
        player._save_config()
        print("Configuration saved:")
        print(f"  Player: {player.config['player']}")
        print(f"  Download dir: {player.config['download_dir']}")

if __name__ == '__main__':
    main()