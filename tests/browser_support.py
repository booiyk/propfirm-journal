"""Pilih engine Playwright yang sama untuk seluruh suite browser."""
import os
import sys

BROWSERS = ('chromium', 'firefox', 'webkit')
BROWSER_NAME = os.environ.get('JOURNAL_BROWSER', 'chromium').strip().lower()
if BROWSER_NAME not in BROWSERS:
    raise ValueError(f'JOURNAL_BROWSER harus salah satu dari {", ".join(BROWSERS)}.')
# Option-Tab adalah navigasi semua kontrol bawaan WebKit macOS, tanpa mengubah pengaturan sistem.
KEYBOARD_TAB = 'Alt+Tab' if BROWSER_NAME == 'webkit' and sys.platform == 'darwin' else 'Tab'


def launch_browser(playwright):
    if BROWSER_NAME == 'firefox':
        # Mekanisme tes Mozilla menjawab tolak hanya pada profil sementara Playwright.
        return playwright.firefox.launch(firefox_user_prefs={
            'dom.storageManager.prompt.testing': True,
            'dom.storageManager.prompt.testing.allow': False,
        })
    # WebKit menguji engine pengganti; hasilnya bukan sertifikasi Safari asli.
    return getattr(playwright, BROWSER_NAME).launch()
