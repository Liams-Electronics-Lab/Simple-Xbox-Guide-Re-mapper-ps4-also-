#!/usr/bin/env python3
"""
Controller Input Listener

A Python application that listens for Xbox and PS4 controller button inputs
and launches external applications when specific buttons are pressed.

Features:
- Automatically detects and terminates existing instances before starting
- Cross-platform controller support (Xbox and PlayStation)
- System tray integration for silent operation
- Configurable button mappings and applications

Author: GitHub Copilot
Date: August 2025
"""

import pygame
import subprocess
import time
import json
import logging
import sys
import configparser
import tkinter as tk
from tkinter import messagebox
import threading
import os
from pathlib import Path
import psutil

# Try to import pystray for system tray functionality
try:
    import pystray
    from pystray import MenuItem as item
    from PIL import Image, ImageDraw
    TRAY_AVAILABLE = True
except ImportError:
    TRAY_AVAILABLE = False
    print("Warning: pystray and/or Pillow not installed. System tray functionality will be limited.")
    print("Install with: pip install pystray pillow")

# Configure logging (initial setup - file logging will be added conditionally)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

def check_and_terminate_existing_instances():
    """Check for and terminate any existing instances of this application."""
    try:
        current_pid = os.getpid()
        current_process = psutil.Process(current_pid)
        terminated_count = 0
        
        logging.info(f"Single instance check: Current PID {current_pid}")
        
        # Determine if we're running as script or EXE
        is_exe = getattr(sys, 'frozen', False)
        if is_exe:
            # Running as EXE - look for processes with our EXE name
            current_exe_name = os.path.basename(sys.executable).lower()
            logging.info(f"Running as EXE: {current_exe_name}")
            search_criteria = current_exe_name
        else:
            # Running as Python script - look for controller_listener.py
            current_cmdline = current_process.cmdline()
            if len(current_cmdline) > 1:
                script_path = current_cmdline[1]
                if 'controller_listener.py' in script_path.lower():
                    search_criteria = 'controller_listener.py'
                    logging.info(f"Running as Python script: {script_path}")
                else:
                    logging.info("Could not determine script path - skipping instance check")
                    return
            else:
                logging.info("Could not determine script path - skipping instance check")
                return
        
        logging.info(f"Looking for existing instances matching: {search_criteria}")
        
        # Use a lock file approach for additional safety
        lock_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'controller_listener.lock')
        
        # Check if lock file exists and process is still running
        if os.path.exists(lock_file_path):
            try:
                with open(lock_file_path, 'r') as f:
                    old_pid = int(f.read().strip())
                
                # Check if the process is still running
                if psutil.pid_exists(old_pid) and old_pid != current_pid:
                    try:
                        old_process = psutil.Process(old_pid)
                        if old_process.is_running():
                            logging.info(f"Found existing instance via lock file: PID {old_pid}")
                            old_process.terminate()
                            try:
                                old_process.wait(timeout=3)
                                logging.info(f"Gracefully terminated PID {old_pid} (from lock file)")
                                terminated_count += 1
                            except psutil.TimeoutExpired:
                                old_process.kill()
                                logging.info(f"Force killed PID {old_pid} (from lock file)")
                                terminated_count += 1
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                
                # Remove stale lock file
                os.remove(lock_file_path)
            except (ValueError, IOError):
                # Invalid or unreadable lock file
                try:
                    os.remove(lock_file_path)
                except:
                    pass
        
        # Scan for processes using the search criteria
        current_create_time = current_process.create_time()
        for process in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time']):
            try:
                # Skip the current process
                if process.info['pid'] == current_pid:
                    continue
                
                is_match = False
                
                if is_exe:
                    # For EXE: match by process name
                    process_name = process.info['name'].lower()
                    if process_name == search_criteria:
                        is_match = True
                else:
                    # For Python script: match by command line
                    if process.info['cmdline'] and len(process.info['cmdline']) > 1:
                        for arg in process.info['cmdline']:
                            if search_criteria in arg.lower():
                                is_match = True
                                break
                
                if is_match:
                    # Only terminate processes that started before us
                    if process.info['create_time'] < current_create_time:
                        logging.info(f"Found older instance: PID {process.info['pid']}")
                        if process.info['cmdline']:
                            logging.info(f"  Command: {' '.join(process.info['cmdline'])}")
                        else:
                            logging.info(f"  Process: {process.info['name']}")
                        
                        # Try to terminate gracefully first
                        process_obj = psutil.Process(process.info['pid'])
                        if process_obj.is_running():
                            process_obj.terminate()
                            
                            # Wait a bit for graceful termination
                            try:
                                process_obj.wait(timeout=3)
                                logging.info(f"Gracefully terminated PID {process.info['pid']}")
                                terminated_count += 1
                            except psutil.TimeoutExpired:
                                # Force kill if graceful termination failed
                                if process_obj.is_running():
                                    process_obj.kill()
                                    logging.info(f"Force killed PID {process.info['pid']}")
                                    terminated_count += 1
                    else:
                        logging.debug(f"Skipping newer process PID {process.info['pid']} (started after current process)")
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
            except Exception as e:
                logging.debug(f"Error checking process: {e}")
                continue
        
        # Create new lock file with current PID
        try:
            with open(lock_file_path, 'w') as f:
                f.write(str(current_pid))
            logging.debug(f"Created lock file: {lock_file_path}")
        except Exception as e:
            logging.warning(f"Could not create lock file: {e}")
        
        if terminated_count > 0:
            logging.info(f"Terminated {terminated_count} existing instance(s)")
            time.sleep(1)  # Small delay to ensure cleanup
        else:
            logging.info("No older instances found to terminate")
            
    except Exception as e:
        logging.error(f"Error checking for existing instances: {e}")

class ControllerListener:
    def __init__(self, settings_file='settings.ini'):
        """Initialize the controller listener."""
        self.settings_file = settings_file
        self.settings = self.load_settings()
        self.running = False
        self.controllers = {}
        self.button_states = {}
        self.tray_icon = None
        self.silent_mode = self.settings.getboolean('General', 'silent_mode', fallback=True)
        
        # Hide console window if in silent mode
        if self.silent_mode:
            self.hide_console_window()
        
        # Initialize pygame
        pygame.init()
        pygame.joystick.init()
        
        logging.info("Controller Listener initialized")
    
    def load_settings(self):
        """Load settings from INI file."""
        settings = configparser.ConfigParser()
        
        # Default settings
        default_settings = {
            'Xbox': {
                'button_index': '10',
                'application': 'notepad.exe'
            },
            'PlayStation': {
                'button_index': '5', 
                'application': 'calc.exe'
            },
            'General': {
                'polling_rate': '0.1',
                'controller_check_interval': '5.0',
                'debug_logging': 'false',
                'silent_mode': 'true'
            }
        }
        
        try:
            if Path(self.settings_file).exists():
                settings.read(self.settings_file)
                
                # Ensure all required sections and keys exist
                for section, keys in default_settings.items():
                    if not settings.has_section(section):
                        settings.add_section(section)
                    for key, default_value in keys.items():
                        if not settings.has_option(section, key):
                            settings.set(section, key, default_value)
                
                # Write back any missing defaults
                with open(self.settings_file, 'w') as f:
                    settings.write(f)
                    
            else:
                # Create default settings file with comments
                self.create_default_settings_file()
                settings.read(self.settings_file)
                
        except Exception as e:
            logging.error(f"Error loading settings: {e}")
            logging.info("Creating new default settings file...")
            # Create default settings file and reload
            self.create_default_settings_file()
            try:
                settings.read(self.settings_file)
            except Exception as fallback_error:
                logging.error(f"Failed to create default settings: {fallback_error}")
                # Return default settings as fallback
                for section, keys in default_settings.items():
                    settings.add_section(section)
                    for key, value in keys.items():
                        settings.set(section, key, value)
        
        # Set debug logging level if enabled
        if settings.getboolean('General', 'debug_logging', fallback=False):
            logging.getLogger().setLevel(logging.DEBUG)
            logging.info("Debug mode enabled")
            
        return settings
    
    def create_default_settings_file(self):
        """Create a default settings.ini file with comments."""
        default_content = """[Xbox]
# Button index to listen for (Xbox button is usually 10, but may vary by controller)
# Application to launch when the button is pressed
button_index = 10
application = notepad.exe

[PlayStation]
# Button index to listen for (PS button is usually 12, but may vary by controller)  
# Application to launch when the button is pressed
button_index = 12
application = calc.exe

[General]
# How often to check for input (in seconds)
polling_rate = 0.1

# Check for new controllers every X seconds
controller_check_interval = 5.0

# Enable debug logging (shows all button presses)
debug_logging = false

# Run in silent mode (system tray only, no console window)
silent_mode = true
"""
        
        try:
            with open(self.settings_file, 'w') as f:
                f.write(default_content)
            logging.info(f"Created default settings file: {self.settings_file}")
        except Exception as e:
            logging.error(f"Error creating default settings file: {e}")
            raise
    
    def hide_console_window(self):
        """Hide the console window on Windows."""
        try:
            if os.name == 'nt':  # Windows
                import ctypes
                ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 0)
                logging.info("Console window hidden (silent mode)")
        except Exception as e:
            logging.error(f"Failed to hide console window: {e}")
    
    def create_tray_icon_image(self):
        """Create a simple icon for the system tray."""
        # Create a simple icon image
        width = height = 64
        image = Image.new('RGB', (width, height), color='black')
        draw = ImageDraw.Draw(image)
        
        # Draw a simple gamepad icon
        # Controller body
        draw.rectangle([16, 24, 48, 40], fill='white', outline='white')
        # D-pad
        draw.rectangle([20, 28, 24, 36], fill='black')
        draw.rectangle([18, 30, 26, 34], fill='black')
        # Buttons
        draw.ellipse([38, 28, 42, 32], fill='black')
        draw.ellipse([42, 30, 46, 34], fill='black')
        
        return image
    
    def setup_system_tray(self):
        """Set up the system tray icon and menu."""
        if not TRAY_AVAILABLE:
            logging.warning("System tray not available (pystray/PIL not installed)")
            return None
        
        try:
            icon_image = self.create_tray_icon_image()
            
            menu = pystray.Menu(
                item('Controller Listener', lambda: None, enabled=False),
                item('by Liams Electronics Lab', lambda: None, enabled=False),
                item('---', lambda: None),
                item('Status', self.show_status),
                item('---', lambda: None),
                item('Quit', self.quit_application)
            )
            
            self.tray_icon = pystray.Icon("ControllerListener", icon_image, "Controller Listener", menu)
            return self.tray_icon
            
        except Exception as e:
            logging.error(f"Failed to create system tray icon: {e}")
            return None
    
    def show_status(self, icon=None, item=None):
        """Show status dialog."""
        try:
            controller_count = len(self.controllers)
            if controller_count > 0:
                controller_list = "\n".join([f"- {info['name']} ({info['type']})" for info in self.controllers.values()])
                status_msg = f"Controller Listener is running\n\nConnected controllers ({controller_count}):\n{controller_list}"
            else:
                status_msg = "Controller Listener is running\n\nNo controllers connected"
            
            # Create a hidden root window for the messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("Controller Listener Status", status_msg)
            root.destroy()
        except Exception as e:
            logging.error(f"Error showing status: {e}")
    
    def show_console(self, icon=None, item=None):
        """Show the console window."""
        try:
            if os.name == 'nt':  # Windows
                import ctypes
                ctypes.windll.user32.ShowWindow(ctypes.windll.kernel32.GetConsoleWindow(), 1)
                logging.info("Console window shown")
        except Exception as e:
            logging.error(f"Failed to show console window: {e}")
    
    def quit_application(self, icon=None, item=None):
        """Quit the application."""
        logging.info("Quit requested from system tray")
        self.running = False
        if self.tray_icon:
            self.tray_icon.stop()
    
    def detect_controllers(self, silent=False):
        """Detect and initialize connected controllers."""
        controller_count = pygame.joystick.get_count()
        
        if controller_count == 0:
            if not silent:
                logging.warning("No controllers detected")
            return False
        
        for i in range(controller_count):
            try:
                controller = pygame.joystick.Joystick(i)
                controller.init()
                controller_name = controller.get_name().lower()
                
                self.controllers[i] = {
                    'joystick': controller,
                    'name': controller_name,
                    'type': self.identify_controller_type(controller_name)
                }
                
                # Initialize button states
                self.button_states[i] = {}
                for button_idx in range(controller.get_numbuttons()):
                    self.button_states[i][button_idx] = False
                
                logging.info(f"Controller {i}: {controller_name} ({self.controllers[i]['type']})")
                
            except Exception as e:
                logging.error(f"Error initializing controller {i}: {e}")
        
        return len(self.controllers) > 0
    
    def identify_controller_type(self, controller_name):
        """Identify controller type based on name."""
        controller_name = controller_name.lower()
        
        if any(keyword in controller_name for keyword in ['xbox', '360', 'one']):
            return 'xbox'
        elif any(keyword in controller_name for keyword in ['playstation', 'ps4', 'ps5', 'dualshock', 'dualsense']):
            return 'playstation'
        else:
            return 'unknown'
    
    def get_special_button_index(self, controller_type):
        """Get the button index for the special button based on controller type."""
        try:
            if controller_type == 'xbox':
                return self.settings.getint('Xbox', 'button_index', fallback=10)
            elif controller_type == 'playstation':
                return self.settings.getint('PlayStation', 'button_index', fallback=12)
            else:
                return None
        except Exception as e:
            logging.error(f"Error reading button index for {controller_type}: {e}")
            # Fallback to defaults
            return 10 if controller_type == 'xbox' else 12 if controller_type == 'playstation' else None
    
    def launch_application(self, app_path):
        """Launch an external application."""
        try:
            logging.info(f"Launching application: {app_path}")
            subprocess.Popen(app_path, shell=True)
            return True
        except Exception as e:
            logging.error(f"Error launching application {app_path}: {e}")
            return False
    
    def handle_button_press(self, controller_id, button_index, controller_type):
        """Handle button press events."""
        special_button_index = self.get_special_button_index(controller_type)
        
        if button_index == special_button_index:
            try:
                if controller_type == 'xbox':
                    app_to_launch = self.settings.get('Xbox', 'application', fallback='notepad.exe')
                    logging.info(f"Xbox button (button {button_index}) pressed!")
                elif controller_type == 'playstation':
                    app_to_launch = self.settings.get('PlayStation', 'application', fallback='calc.exe')
                    logging.info(f"PlayStation button (button {button_index}) pressed!")
                else:
                    return
                
                self.launch_application(app_to_launch)
            except Exception as e:
                logging.error(f"Error handling button press: {e}")
    
    def run(self):
        """Main loop to listen for controller input."""
        self.running = True
        
        # Set up system tray if in silent mode
        if self.silent_mode and TRAY_AVAILABLE:
            self.tray_icon = self.setup_system_tray()
            if self.tray_icon:
                # Run the tray icon in a separate thread
                tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True)
                tray_thread.start()
                logging.info("System tray icon started")
        
        # Try to detect controllers initially, but don't exit if none found
        if not self.detect_controllers():
            logging.warning("No controllers detected at startup. Will keep checking for controllers...")
        
        logging.info("Controller listener started. Press Ctrl+C to stop.")
        
        try:
            last_controller_check = time.time()
            controller_check_interval = self.settings.getfloat('General', 'controller_check_interval', fallback=5.0)
            
            while self.running:
                # Periodically check for new controllers if none are currently connected
                current_time = time.time()
                if (not self.controllers and 
                    current_time - last_controller_check >= controller_check_interval):
                    
                    if self.detect_controllers(silent=True) and self.controllers:
                        logging.info("Controllers detected! Ready to listen for button presses.")
                    last_controller_check = current_time
                
                # Handle pygame events
                for event in pygame.event.get():
                    if event.type == pygame.JOYBUTTONDOWN:
                        controller_id = event.joy
                        button_index = event.button
                        
                        if controller_id in self.controllers:
                            controller_info = self.controllers[controller_id]
                            controller_type = controller_info['type']
                            
                            logging.debug(f"Button {button_index} pressed on controller {controller_id}")
                            self.handle_button_press(controller_id, button_index, controller_type)
                    
                    elif event.type == pygame.JOYDEVICEADDED:
                        logging.info("Controller connected")
                        self.detect_controllers()
                    
                    elif event.type == pygame.JOYDEVICEREMOVED:
                        logging.info("Controller disconnected")
                        # Re-detect controllers
                        self.controllers.clear()
                        self.button_states.clear()
                        self.detect_controllers()
                
                # Small delay to prevent excessive CPU usage
                time.sleep(self.settings.getfloat('General', 'polling_rate', fallback=0.1))
                
        except KeyboardInterrupt:
            logging.info("Controller listener stopped by user")
        except Exception as e:
            logging.error(f"Error in main loop: {e}")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources."""
        self.running = False
        
        # Stop system tray icon
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception as e:
                logging.error(f"Error stopping tray icon: {e}")
        
        # Clean up lock file
        try:
            lock_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'controller_listener.lock')
            if os.path.exists(lock_file_path):
                # Verify the lock file contains our PID before removing it
                try:
                    with open(lock_file_path, 'r') as f:
                        lock_pid = int(f.read().strip())
                    if lock_pid == os.getpid():
                        os.remove(lock_file_path)
                        logging.debug("Removed lock file")
                except (ValueError, IOError):
                    # Invalid lock file, remove it anyway
                    os.remove(lock_file_path)
        except Exception as e:
            logging.debug(f"Error cleaning up lock file: {e}")
        
        pygame.quit()
        logging.info("Controller listener cleaned up")

def main():
    """Main function."""
    # Check if we should run in silent mode by quickly loading settings
    try:
        temp_settings = configparser.ConfigParser()
        if Path('settings.ini').exists():
            temp_settings.read('settings.ini')
            silent_mode = temp_settings.getboolean('General', 'silent_mode', fallback=True)
        else:
            silent_mode = True  # Default to silent mode
    except:
        silent_mode = True
    
    # Only show console output if not in silent mode
    if not silent_mode:
        print("=" * 25)
        print("Controller Input Listener, made by Liam's Electronics Lab ")
        print("=" * 25)
        print("https://github.com/Liams-Electronics-Lab")
        print("https://www.youtube.com/@Slot1Gamer")
        print("=" * 25)
        print("This application listens for Xbox and PlayStation controller button presses")
        print("and launches external applications when the configured buttons are pressed.")
        print()
        print("Configuration is stored in 'settings.ini'")
        print("You can edit this file to customize:")
        print("- Which button indices to listen for")
        print("- Which applications to launch") 
        print("- Polling rates and other settings")
        print("- Silent mode (system tray only)")
        print()
        print("The application will keep running and automatically detect controllers")
        print("when they are connected. Press Ctrl+C to stop the listener")
        print()
        print("To find button mapping, enable debug logging in settings.ini")
    
    # Check for and terminate any existing instances before starting
    check_and_terminate_existing_instances()
    
    listener = ControllerListener()
    
    # If in silent mode and no tray available, show a brief message
    if silent_mode and not TRAY_AVAILABLE:
        print("Running in silent mode, but system tray not available.")
        print("Install pystray and pillow for full silent mode: pip install pystray pillow")
        print("Press Ctrl+C to stop.")
    
    try:
        listener.run()
    except KeyboardInterrupt:
        if not silent_mode:
            print("\nShutting down...")
        listener.cleanup()

if __name__ == "__main__":
    main()
