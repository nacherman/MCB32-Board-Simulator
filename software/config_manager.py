"""
@file      config_manager.py
@project   MCB32 Simulator
@author    Nils Achermann
@date      2026-04-05
@license   Apache License 2.0

@brief     Centralized configuration file management.

Handles config file location for both development and PyInstaller builds.
Config is saved in a location that persists and is writable by the user.
"""

import os
import sys
import json
from pathlib import Path


def get_application_path():
    """
    Get the application's base directory.
    Works correctly whether running from source or PyInstaller bundle.
    """
    if getattr(sys, 'frozen', False):
        # Running as compiled executable (PyInstaller)
        # sys.executable points to the .exe file
        return os.path.dirname(sys.executable)
    else:
        # Running from source
        # Go up from software/ to project root
        return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_config_directory():
    """
    Get the directory where configuration should be stored.
    
    Priority:
    1. Application installation directory (if writable)
    2. User's AppData directory (fallback for Program Files installs)
    """
    app_path = get_application_path()
    
    # Try to use the application directory first
    config_dir = app_path
    test_file = os.path.join(config_dir, '.write_test')
    
    try:
        # Test if we can write to the app directory
        with open(test_file, 'w') as f:
            f.write('test')
        os.remove(test_file)
        # Directory is writable, use it
        return config_dir
    except (PermissionError, OSError):
        # Can't write to app directory (e.g., Program Files)
        # Fall back to user's AppData
        appdata = os.getenv('APPDATA')
        if appdata:
            config_dir = os.path.join(appdata, 'MCB32Simulator')
            os.makedirs(config_dir, exist_ok=True)
            return config_dir
        else:
            # Last resort: user's home directory
            home = str(Path.home())
            config_dir = os.path.join(home, '.mcb32simulator')
            os.makedirs(config_dir, exist_ok=True)
            return config_dir


def get_config_file_path():
    """Get the full path to the simulator_config.json file."""
    config_dir = get_config_directory()
    return os.path.join(config_dir, 'simulator_config.json')


def load_config():
    """
    Load configuration from JSON file.
    Returns default config if file doesn't exist or is invalid.
    """
    defaults = {
        'color_scheme': 'dark',
        'board_rotation': 0,
        'view_mode': 'board',
        'keil_path': '',
        'theme': 'dark',
        'auto_save': True,
        'show_welcome': True,
    }
    
    config_file = get_config_file_path()
    
    # Also check the application directory for installer-created config
    app_config = os.path.join(get_application_path(), 'simulator_config.json')
    
    # Priority: user config > installer config > defaults
    config_to_load = config_file if os.path.exists(config_file) else app_config
    
    if os.path.exists(config_to_load):
        try:
            with open(config_to_load, 'r', encoding='utf-8') as f:
                data = json.load(f)
                defaults.update(data)
                
            # If we loaded from installer location, migrate to user location
            if config_to_load == app_config and config_to_load != config_file:
                try:
                    save_config(defaults)  # Save to proper user location
                except:
                    pass  # If migration fails, we'll keep using installer location
                    
        except (FileNotFoundError, json.JSONDecodeError) as e:
            print(f"Warning: Could not load config from {config_to_load}: {e}")
    
    return defaults


def save_config(config):
    """
    Save configuration to JSON file.
    Creates directory if it doesn't exist.
    """
    config_file = get_config_file_path()
    
    try:
        # Ensure directory exists
        os.makedirs(os.path.dirname(config_file), exist_ok=True)
        
        # Save configuration
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        
        return True
    except Exception as e:
        print(f"Error saving config to {config_file}: {e}")
        return False


def get_resource_path(relative_path):
    """
    Get absolute path to a resource file.
    Works for development and PyInstaller builds.
    
    Args:
        relative_path: Path relative to application root (e.g., 'software/gui/icon.png')
    
    Returns:
        Absolute path to the resource
    """
    base_path = get_application_path()
    return os.path.join(base_path, relative_path)


# Backwards compatibility - expose CONFIG_FILE as module variable
CONFIG_FILE = get_config_file_path()


if __name__ == "__main__":
    # Test the configuration manager
    print("Application Path:", get_application_path())
    print("Config Directory:", get_config_directory())
    print("Config File Path:", get_config_file_path())
    print()
    
    # Test load
    config = load_config()
    print("Current config:", json.dumps(config, indent=2))
    print()
    
    # Test save
    config['test_key'] = 'test_value'
    if save_config(config):
        print("Config saved successfully")
    else:
        print("Failed to save config")
    
    # Test reload
    reloaded = load_config()
    print("Reloaded config:", json.dumps(reloaded, indent=2))
