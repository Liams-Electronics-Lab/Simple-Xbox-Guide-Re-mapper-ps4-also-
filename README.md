# Controller Input Listener AKA Simple Xbox Guide Remapper 

A lightweight Python application that listens for Xbox and PlayStation controller button inputs and launches external applications when specific buttons are pressed.
I needed a simple tool to replace the xbox game bar on windows 11 with my own application, gamebar needs to be disabled in windows settings for this to work correctly.


## What can it launch?

Pretty much anything that can be done in a single line in command prompt, for example;

C:\Windows\System32\SndVol.exe
or
C:\Scripts\Powershell.ps1

If the executable is in System32, you can just put that executable without a path.
The application defualt is launches Calculator or Notepad, when the Xbox or PS buttons are pressed.
<img width="1115" height="628" alt="Screenshot 2025-08-07 203133" src="https://github.com/user-attachments/assets/db7a900b-331a-4098-b8bf-31752e94f787" />

## Special Features

Not much, to avoid multiple instances causing issues, at launch the program checks if another instnace is running and closes the older instance.
WHY?
I made this app for a specific kiosk use, I wanted the quickest way to relaunch the app if needed.

Two pre-built executables are included;
```ini
controller_listener -console.exe  # Launches the normal tray app but the console is visible, easy to troubleshoot and work out button mapping

controller_listener.exe    # Just a tray app, rightclick on the icon for a menu
```
<img width="308" height="172" alt="Screenshot 2025-08-07 203110" src="https://github.com/user-attachments/assets/65f4ed0a-ea5a-4cec-98dc-d8e7b0fbabb7" />

## Configuration

The application uses a `settings.ini` file for configuration:

```ini
[Xbox]
button_index = 10          # Xbox button (guide button)
application = notepad.exe  # Application to launch

[PlayStation] 
button_index = 5           # PS button (home button)
application = calc.exe     # Application to launch

[General]
polling_rate = 0.1                    # Input polling frequency
controller_check_interval = 5.0       # Controller detection frequency
debug_logging = false                 # Enable debug output
silent_mode = true                    # Start with console minimized (only applies if built without --noconsole flag, or using the premade -console.exe)
```
### System Requirements
- Python 3.6 or higher
- Windows
- Xbox or PlayStation controller (USB or Bluetooth)

### Python Dependencies
```
pygame>=2.5.0      # Controller input handling
pystray>=0.19.0    # System tray functionality  
pillow>=9.0.0      # Icon creation for system tray
psutil>=5.9.0      # Process management and single instance control
```


## Author

Created by **Liam's Electronics Lab**
- GitHub: https://github.com/LiamsElectronicsLab
- YouTube: https://www.youtube.com/@Slot1Gamer
