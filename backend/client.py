import asyncio
import json
import sys
import threading
import requests
import websockets
import signal
from getpass import getpass

BASE_URL = "http://127.0.0.1:8000"
WS_BASE_URL = "ws://127.0.0.1:8000/ws"

class KaraokeClient:
    def __init__(self):
        self.token = None
        self.username = None
        self.ws = None
        self.ws_thread = None
        self.session_thread = None
        self.session_ws = None
        self.loop = asyncio.new_event_loop()
        self.session_loop = asyncio.new_event_loop()
        self.running = True
        self._setup_signals()

    def _setup_signals(self):
        signal.signal(signal.SIGINT, self._handle_exit_signal)
        signal.signal(signal.SIGTERM, self._handle_exit_signal)

    def _handle_exit_signal(self, signum, frame):
        print(f"\nCaught signal {signum}. Cleaning up...")
        self.logout()
        sys.exit(0)

    def logout(self):
        if not self.token:
            return

        print("\nLogging out...")
        try:
            if self.session_ws:
                asyncio.run_coroutine_threadsafe(self.session_ws.close(), self.session_loop)
                if self.session_thread:
                    self.session_thread.join(timeout=2)
                self.session_ws = None
                self.session_thread = None

            res = requests.post(
                f"{BASE_URL}/logout",
                cookies={"access_token": self.token}
            )
            if res.status_code == 200:
                print("Logout successful.")
            else:
                print(f"Logout failed: {res.text}")
        except Exception as e:
            print(f"Error during logout: {e}")
        finally:
            self.token = None
            self.username = None

    def register(self):
        print("\n--- Register ---")
        username = input("Username: ")
        password = getpass("Password: ")
        try:
            res = requests.post(f"{BASE_URL}/register", json={"username": username, "password": password})
            if res.status_code == 200:
                print("Registration successful!")
            else:
                print(f"Registration failed: {res.text}")
        except Exception as e:
            print(f"Error: {e}")

    def login(self):
        print("\n--- Login ---")
        username = input("Username: ")
        password = getpass("Password: ")
        try:
            res = requests.post(f"{BASE_URL}/login", data={"username": username, "password": password})
            if res.status_code == 200:
                data = res.json()
                self.token = data.get("access_token")
                self.username = username
                print(f"Login successful! Welcome {username}.")
                
                # Start session WebSocket
                self.session_thread = threading.Thread(target=self._start_session_loop, daemon=True)
                self.session_thread.start()
            else:
                print(f"Login failed: {res.text}")
        except Exception as e:
            print(f"Error: {e}")

    async def _session_listen(self):
        uri = f"{WS_BASE_URL.replace('/ws', '/ws/session')}?token={self.token}"
        try:
            async with websockets.connect(uri) as websocket:
                self.session_ws = websocket
                while self.running:
                    try:
                        await websocket.recv()
                    except websockets.exceptions.ConnectionClosed:
                        break
        except Exception as e:
            # print(f"Session WS Error: {e}")
            pass
        finally:
            self.session_ws = None

    def _start_session_loop(self):
        asyncio.set_event_loop(self.session_loop)
        self.session_loop.run_until_complete(self._session_listen())

    def book_room(self):
        if not self.token:
            print("Please login first.")
            return

        print("\n--- Book Room ---")
        room_number = input("Room Number: ")
        customer_name = input("Customer Name: ")
        
        headers = {"Authorization": f"Bearer {self.token}"}

        try:
            res = requests.post(
                f"{BASE_URL}/book-room", 
                json={"room_number": room_number, "customer_name": customer_name},
                cookies={"access_token": self.token}
            )
            if res.status_code == 200:
                print(f"Room booked successfully! Response: {res.json()}")
            else:
                print(f"Booking failed: {res.text}")
        except Exception as e:
            print(f"Error: {e}")

    async def _ws_listen(self, room_id):
        uri = f"{WS_BASE_URL}/{room_id}?token={self.token}"
        try:
            async with websockets.connect(uri) as websocket:
                self.ws = websocket
                print(f"\nConnected to Room {room_id}!")
                
                # Signal success
                self.connection_result = {"success": True, "error": None}
                self.connection_event.set()
                
                while self.running:
                    try:
                        message = await websocket.recv()
                        print(f"\n[Notification]: {message}")
                    except websockets.exceptions.ConnectionClosed as e:
                        print(f"\n Đã rời khỏi phòng")
                        # If we lose connection mid-game, we should probably exit loop or handle it
                        break
        except websockets.exceptions.InvalidStatusCode as e:
             # HTTP error (e.g. 403 if rejected before accept or some other handshake error)
             self.connection_result = {"success": False, "error": f"HTTP {e.status_code}"}
             self.connection_event.set()
        except websockets.exceptions.ConnectionClosed as e:
             # Rejected properly with close frame (e.g. 1008) immediately
             self.connection_result = {"success": False, "error": f"{e.reason}"}
             self.connection_event.set()
        except Exception as e:
            # Generic error
            self.connection_result = {"success": False, "error": str(e)}
            self.connection_event.set()
        finally:
            self.ws = None
            # Ensure event is set so we don't hang
            if not self.connection_event.is_set():
                 self.connection_result = {"success": False, "error": "Unknown error (finally)"}
                 self.connection_event.set()

    def _start_ws_loop(self, room_id):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._ws_listen(room_id))

    def join_room(self):
        if not self.token:
            print("Please login first.")
            return

        room_id = input("Enter Room ID to join (e.g., room1): ")
        
        # Check if room exists via HTTP first to avoid WS race condition
        try:
            res = requests.get(f"{BASE_URL}/check-room/{room_id}")
            if res.status_code != 200:
                print(f"Error: {res.json().get('detail', 'Unknown error')}")
                return
        except Exception as e:
            print(f"Error checking room: {e}")
            return
        
        # Reset event and result
        self.connection_event = threading.Event()
        self.connection_result = None
        
        # Start WebSocket in a separate thread
        self.ws_thread = threading.Thread(target=self._start_ws_loop, args=(room_id,), daemon=True)
        self.ws_thread.start()
        
        print("Connecting...")
        # Wait for connection result
        if self.connection_event.wait(timeout=5):
            if self.connection_result and self.connection_result["success"]:
                 pass # Proceed
            else:
                 error_msg = self.connection_result["error"] if self.connection_result else "Unknown Error"
                 print(f"Failed to join room: {error_msg}")
                 self.ws_thread.join(timeout=1)
                 return
        else:
             print("Connection timed out.")
             return

        # Inner loop for room actions
        while True:
            print(f"\n--- Room: {room_id} ---")
            print("1. Select Song")
            print("2. Leave Room")
            choice = input("Choice: ")

            if choice == "1":
                self.select_song()
            elif choice == "2":
                self.running = False 
                if self.ws:
                    asyncio.run_coroutine_threadsafe(self.ws.close(), self.loop)
                self.ws_thread.join(timeout=2)
                self.running = True # Reset for next time
                self.ws_thread = None
                break
            else:
                print("Invalid choice.")

    def select_song(self):
        if not self.ws:
            print("Not connected to a room.")
            return
        
        song_name = input("Enter song name: ")
        payload = {
            "action": "select_song",
            "song_name": song_name
        }
        # Send via the event loop running in the thread
        future = asyncio.run_coroutine_threadsafe(self.ws.send(json.dumps(payload)), self.loop)
        try:
            future.result(timeout=5)
            print(f"Request sent to select {song_name}")
        except Exception as e:
            print(f"Error sending request: {e}")

    def main_menu(self):
        while True:
            print("\n=== Karaoke Client ===")
            if self.username:
                print(f"Logged in as: {self.username}")
            print("1. Register")
            print("2. Login")
            print("3. Book Room")
            print("4. Join Room")
            print("5. Exit")
            
            choice = input("Select an option: ")

            if choice == "1":
                self.register()
            elif choice == "2":
                self.login()
            elif choice == "3":
                self.book_room()
            elif choice == "4":
                self.join_room()
            elif choice == "5":
                self.logout()
                print("Goodbye!")
                sys.exit(0)

            else:
                print("Hãy chọn đúng option")

if __name__ == "__main__":
    client = KaraokeClient()
    try:
        client.main_menu()
    except KeyboardInterrupt:
        print("\nExiting...")
        sys.exit(0)
