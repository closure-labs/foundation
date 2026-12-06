"""Check GIO's desktop ID and URI handler against the same executable."""

import ctypes
import os
import sys


gio = ctypes.CDLL(sys.argv[1])
gio.g_desktop_app_info_new.argtypes = [ctypes.c_char_p]
gio.g_desktop_app_info_new.restype = ctypes.c_void_p
gio.g_app_info_get_default_for_uri_scheme.argtypes = [ctypes.c_char_p]
gio.g_app_info_get_default_for_uri_scheme.restype = ctypes.c_void_p
gio.g_app_info_get_executable.argtypes = [ctypes.c_void_p]
gio.g_app_info_get_executable.restype = ctypes.c_char_p

expected = os.fsencode(sys.argv[2])
shortcut = gio.g_desktop_app_info_new(b"chatgpt.desktop")
uri_handler = gio.g_app_info_get_default_for_uri_scheme(b"codex")
assert shortcut and gio.g_app_info_get_executable(shortcut) == expected, "Unexpected GNOME shortcut"
assert uri_handler and gio.g_app_info_get_executable(uri_handler) == expected, "Unexpected codex URI handler"
