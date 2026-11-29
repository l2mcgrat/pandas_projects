"""Public markup for content that lives in the vault: lock screens and the mounts for the two apps.

Nothing here contains vault content. A slot names a sealed file under assets/vault/; the
browser fills it after the passphrase is entered (site_content/web/vault.js).
"""

from __future__ import annotations

from html import escape

from .vault import slug

__all__ = ["VAULT_SCRIPTS", "VAULT_STYLES", "app_mount", "locked_inline", "locked_slot"]

VAULT_STYLES = ("assets/vault.css",)
VAULT_SCRIPTS = ("assets/vault.js",)


def _src(name: str, depth: int) -> str:
    return "../" * depth + f"assets/vault/{slug(name)}.json"


def locked_slot(name: str, depth: int, heading: str, text: str, level: int = 2) -> str:
    """A full-width lock screen that becomes the sealed page once the vault is open.

    Use level=1 when the lock is the whole page, so the page still has a top heading.
    """
    return (f'<div class="vault-slot" data-vault-slot="{escape(name, quote=True)}" data-vault-src="{escape(_src(name, depth), quote=True)}">'
            f'<div class="vault-locked"><h{level}>🔒 {escape(heading)}</h{level}><p data-vault-message>{escape(text)}</p>'
            '<div class="toolbar"><button class="button primary" type="button" data-vault-unlock>Unlock the vault</button></div>'
            '<noscript><p>Unlocking needs JavaScript.</p></noscript></div></div>')


def locked_inline(name: str, depth: int, text: str, before: str = "") -> str:
    """A one-line lock notice, for a sealed readout inside a card. `before` is trusted markup shown while locked."""
    return (f'<div class="vault-slot" data-vault-slot="{escape(name, quote=True)}" data-vault-src="{escape(_src(name, depth), quote=True)}">'
            f'{before}<p class="vault-locked-inline"><span data-vault-message>🔒 {escape(text)}</span>'
            '<button type="button" data-vault-unlock>Unlock</button></p></div>')


def app_mount(app: str, heading: str, text: str) -> str:
    """Where an app that reads and writes encrypted records draws itself after unlocking."""
    return (f'<div class="vault-app" data-vault-app="{escape(app, quote=True)}">'
            f'<div class="vault-locked"><h2>🔒 {escape(heading)}</h2><p data-vault-message>{escape(text)}</p>'
            '<div class="toolbar"><button class="button primary" type="button" data-vault-unlock>Unlock the vault</button></div>'
            '<noscript><p>This tool needs JavaScript.</p></noscript></div></div>')
