"""The Sega Saturn's engine (private branch): where it is, its pinned revision, and our patches on it.

The engine is a private project shared with us (« mstan shared his private Saturn work with us » is all that is said in public). Its
checkout lives outside every repository of ours; a conversion stages a copy in its build folder at the pinned revision and applies our
patch series there (step 4c). Nothing of it is copied into this repository.
"""
from __future__ import annotations

# The engine's commit our patches apply to (its title checkout pins the same).
ENGINE_COMMIT = 'cc19d945637607b67f43f7e60037c39585daa534'
