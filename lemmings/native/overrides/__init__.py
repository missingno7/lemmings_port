"""Hand-written native replacements for hot recovered functions.

Each ``func_1010_XXXX.py`` here is a byte-exact, faster drop-in for the
generated ``lemmings.recovered.func_1010_XXXX`` -- see ../loader.py for the
substitution mechanism and the contract.  A regeneration of the recovered
corpus never touches this package; the acceptance gate is what proves an
override still IS the game.
"""
